"""Polite HTTP fetching: rate limiting, retries, conditional requests, logging.

The rate limiter is a single global gate rather than a per-thread one, and the
fetcher is deliberately single-threaded. That is not a shortcut. A Crawl-delay
of N seconds is a statement about the interval between requests arriving at the
host; any concurrency above one violates it unless the delay is divided by the
worker count, at which point the concurrency has bought nothing. Concurrency 1
is a consequence of the politeness policy, not a limitation of the code.
"""

from __future__ import annotations

import hashlib
import json
import logging
import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import requests

from .robots import AccessPolicy, PolicyDecision, RobotsUnavailable, observe_tdm_meta, robots_url_for

logger = logging.getLogger(__name__)

__all__ = ["Fetcher", "FetchResult", "CrawlLog"]


@dataclass
class FetchResult:
    """Outcome of a single fetch attempt, including the not-fetched cases."""

    url: str
    status: int | None
    text: str | None
    from_cache: bool = False
    skipped: bool = False
    reason: str = ""

    @property
    def ok(self) -> bool:
        """True when usable content was obtained, whether over the wire or from cache.

        A 304 is a success: it means our stored copy is current. Treating it as a
        failure -- as an earlier version of this class did -- silently drops every
        unchanged document on the second run, which is the exact opposite of what
        conditional requests are for.
        """
        return self.text is not None and not self.skipped


@dataclass
class CrawlLog:
    """Structured record of a run.

    Written as JSON Lines so it is both human-readable evidence for the report
    and machine-readable for the run-summary table.
    """

    path: Path
    run_id: str
    started_at: float = field(default_factory=time.time)
    counters: dict[str, int] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)

    def count(self, key: str, amount: int = 1) -> None:
        self.counters[key] = self.counters.get(key, 0) + amount

    def event(self, kind: str, **fields: Any) -> None:
        record = {"run": self.run_id, "t": round(time.time() - self.started_at, 3), "event": kind}
        record.update(fields)
        self.events.append(record)
        logger.info("%s %s", kind, fields)

    def write(self) -> dict[str, Any]:
        summary = {
            "run": self.run_id,
            "event": "run_summary",
            "wall_seconds": round(time.time() - self.started_at, 2),
            **self.counters,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            for record in self.events:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            handle.write(json.dumps(summary, ensure_ascii=False) + "\n")
        return summary


class Fetcher:
    """A robots-aware, rate-limited, conditionally-caching HTTP client."""

    def __init__(
        self,
        user_agent: str,
        log: CrawlLog,
        default_delay: float = 1.0,
        jitter: float = 0.4,
        timeout: float = 30.0,
        max_retries: int = 3,
        backoff_factor: float = 2.0,
        cache_path: Path | None = None,
    ) -> None:
        self.user_agent = user_agent
        self.log = log
        self.default_delay = default_delay
        self.jitter = jitter
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.cache_path = cache_path
        # Session reuse keeps the TCP/TLS connection and any cookies alive, which
        # is itself a politeness measure: fewer handshakes per document fetched.
        self.session = requests.Session()
        self.session.headers["User-Agent"] = user_agent
        self._policies: dict[str, AccessPolicy] = {}
        self._last_request_at: float = 0.0
        self._validators: dict[str, dict[str, str]] = self._load_cache()

    # -- conditional-request cache ----------------------------------------
    #
    # The cache stores the response *body* next to its validators. Storing only
    # ETag/Last-Modified is a trap: the server answers 304, the caller receives
    # no content, and every unchanged page vanishes from the corpus on the second
    # run. Bodies live in a sibling directory keyed by a hash of the URL so that
    # the index file stays small and readable.

    def _load_cache(self) -> dict[str, dict[str, str]]:
        if self.cache_path and self.cache_path.exists():
            return json.loads(self.cache_path.read_text(encoding="utf-8"))
        return {}

    @property
    def _body_dir(self) -> Path | None:
        if self.cache_path is None:
            return None
        return self.cache_path.with_suffix("") / "bodies"

    def _body_path(self, url: str) -> Path | None:
        directory = self._body_dir
        if directory is None:
            return None
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
        return directory / f"{digest}.html"

    def _store_body(self, url: str, text: str) -> None:
        path = self._body_path(url)
        if path is None:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def _load_body(self, url: str) -> str | None:
        path = self._body_path(url)
        if path is None or not path.exists():
            return None
        return path.read_text(encoding="utf-8")

    def save_cache(self) -> None:
        if self.cache_path:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(
                json.dumps(self._validators, indent=2, ensure_ascii=False), encoding="utf-8"
            )

    # -- policy ------------------------------------------------------------

    def policy_for(self, base_url: str) -> AccessPolicy:
        """Fetch and cache the access policy for a host, failing closed."""
        from urllib.parse import urlparse

        host = urlparse(base_url).netloc
        if host in self._policies:
            return self._policies[host]

        robots_url = robots_url_for(base_url)
        try:
            response = self.session.get(robots_url, timeout=self.timeout)
        except requests.RequestException as error:
            raise RobotsUnavailable(f"could not fetch {robots_url}: {error}") from error
        if response.status_code != 200:
            raise RobotsUnavailable(f"{robots_url} returned HTTP {response.status_code}")

        policy = AccessPolicy.from_robots_text(base_url, response.text, self.user_agent)
        self._policies[host] = policy
        self.log.event(
            "robots_parsed",
            host=host,
            crawl_delay=policy.crawl_delay(self.default_delay),
            crawl_delay_source=policy.crawl_delay_source(self.default_delay),
            prose_prohibitions=len(policy.prose_prohibitions),
        )
        return policy

    # -- rate limiting -----------------------------------------------------

    def _wait(self, delay: float) -> None:
        """Sleep until the configured interval since the last request has passed.

        Jitter is added so that a long crawl does not present the host with a
        perfectly periodic request train, which is both a courtesy and a way of
        avoiding synchronisation with the host's own rate-limit windows.
        """
        elapsed = time.monotonic() - self._last_request_at
        wait_for = delay + random.uniform(0, self.jitter) - elapsed
        if wait_for > 0:
            time.sleep(wait_for)
        self._last_request_at = time.monotonic()

    # -- fetching ----------------------------------------------------------

    def get(self, url: str, base_url: str | None = None) -> FetchResult:
        """Fetch one URL if policy allows, honouring the host's crawl delay."""
        policy = self.policy_for(base_url or url)
        decision: PolicyDecision = policy.may_fetch(url)
        if not decision.allowed:
            self.log.count("skipped_by_policy")
            self.log.event("skipped", url=url, reason=decision.reason, source=decision.source)
            return FetchResult(url=url, status=None, text=None, skipped=True, reason=decision.reason)

        delay = policy.crawl_delay(self.default_delay)
        headers: dict[str, str] = {}
        cached = self._validators.get(url, {})
        if "etag" in cached:
            headers["If-None-Match"] = cached["etag"]
        if "last_modified" in cached:
            headers["If-Modified-Since"] = cached["last_modified"]

        for attempt in range(1, self.max_retries + 1):
            self._wait(delay)
            try:
                response = self.session.get(url, headers=headers, timeout=self.timeout)
            except requests.RequestException as error:
                if attempt == self.max_retries:
                    self.log.count("network_errors")
                    self.log.event("network_error", url=url, error=str(error))
                    return FetchResult(url=url, status=None, text=None, reason=str(error))
                time.sleep(delay * (self.backoff_factor ** attempt))
                continue

            # 429 and 5xx are the host asking us to back off; anything else is an
            # answer, even if it is an unwelcome one.
            if response.status_code == 429 or 500 <= response.status_code < 600:
                if attempt == self.max_retries:
                    self.log.count("http_errors")
                    self.log.event("http_error", url=url, status=response.status_code)
                    return FetchResult(url=url, status=response.status_code, text=None)
                retry_after = response.headers.get("Retry-After")
                backoff = float(retry_after) if (retry_after or "").isdigit() else delay * (
                    self.backoff_factor ** attempt
                )
                self.log.event("backoff", url=url, status=response.status_code, seconds=backoff)
                time.sleep(backoff)
                continue

            if response.status_code == 304:
                cached_body = self._load_body(url)
                self.log.count("not_modified")
                self.log.event("not_modified", url=url, body_recovered=cached_body is not None)
                if cached_body is None:
                    # Validators without a body: re-request unconditionally rather
                    # than lose the document.
                    self._validators.pop(url, None)
                    headers = {}
                    continue
                return FetchResult(url=url, status=304, text=cached_body, from_cache=True)

            if response.status_code == 403:
                # Distinguished explicitly so an empty corpus can never be
                # mistaken for "this organisation has no publications".
                self.log.count("forbidden")
                self.log.event(
                    "forbidden",
                    url=url,
                    status=403,
                    cf_mitigated=response.headers.get("cf-mitigated", ""),
                )
                return FetchResult(
                    url=url,
                    status=403,
                    text=None,
                    reason="HTTP 403 -- host refused; check for a bot-management challenge",
                )

            validators: dict[str, str] = {}
            if response.headers.get("ETag"):
                validators["etag"] = response.headers["ETag"]
            if response.headers.get("Last-Modified"):
                validators["last_modified"] = response.headers["Last-Modified"]
            if validators:
                self._validators[url] = validators
                self._store_body(url, response.text)

            self.log.count("fetched")
            observe_tdm_meta(policy, response.text)
            return FetchResult(url=url, status=response.status_code, text=response.text)

        return FetchResult(url=url, status=None, text=None, reason="retries exhausted")
