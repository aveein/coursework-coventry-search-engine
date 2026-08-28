"""Access policy: what this crawler is permitted to fetch, and from whom.

WHY this is more than a ``RobotFileParser`` wrapper. Two failures motivated it.

1. ``urllib.robotparser`` fails *open*. If robots.txt cannot be fetched,
   ``can_fetch`` returns True and ``crawl_delay`` returns None. For a crawler
   whose politeness is being assessed, silence must mean "stop", not "go".

2. ``urllib.robotparser`` does not implement wildcards. Its ``RuleLine.applies_to``
   is a plain ``startswith``, so a rule such as ``Disallow: /*?*format=rss`` --
   which is exactly what Coventry's PurePortal publishes -- matches nothing at
   all, and a crawler trusting the library would fetch the very routes the host
   forbids. RFC 9309 defines ``*`` and ``$`` as significant, so those patterns
   are compiled to regular expressions here and applied alongside the library's
   verdict. ``tests/test_politeness.py`` pins this behaviour.

3. robots.txt directives do not capture what a publisher actually permits. The
   BBC's robots.txt contains no ``Disallow`` covering its news feeds, yet the
   same file states in comment lines -- which no parser reads -- "No creating
   datasets from BBC content" and "No text and data mining (TDM) under Article 4
   of the EU Directive". A crawler that consults only the machine-readable
   directives would conclude it was welcome. Coventry's PurePortal, by contrast,
   serves ``<meta name="tdm-reservation" content="0">``: an explicit statement
   that TDM rights are *not* reserved. Honouring stated policy therefore means
   reading three channels, not one.
"""

from __future__ import annotations

import re
import urllib.robotparser
from dataclasses import dataclass, field
from typing import Sequence
from urllib.parse import urljoin, urlparse

__all__ = ["AccessPolicy", "PolicyDecision", "RobotsUnavailable", "TDM_PROHIBITION_PATTERNS"]


class RobotsUnavailable(RuntimeError):
    """Raised when robots.txt could not be retrieved or parsed.

    Deliberately fatal: continuing would mean crawling without knowing the rules.
    """


# Phrases that, appearing in robots.txt prose or comments, express a prohibition
# that the directive grammar cannot. Matched case-insensitively against comment
# lines only, so an ordinary Disallow path can never trip them.
TDM_PROHIBITION_PATTERNS: tuple[str, ...] = (
    r"no scraping",
    r"no crawling",
    r"systematic extraction",
    r"no creating datasets",
    r"no text and data mining",
    r"opts? out of any statutory exceptions",
    r"reserves all rights",
    r"no use of .* content for training",
)


@dataclass
class PolicyDecision:
    """The outcome of asking whether a URL may be fetched, with its reason.

    The reason string is carried because the crawl log is evidence in the
    report: "skipped" is not a finding, "skipped because robots.txt disallows
    /w/" is.
    """

    allowed: bool
    reason: str
    source: str  # which channel decided: "robots-directive", "robots-prose", "tdm-meta", "allow"


@dataclass(frozen=True)
class PathRule:
    """A single Allow/Disallow rule compiled to a regular expression.

    ``length`` is the raw pattern's length, which RFC 9309 uses to decide which
    of several matching rules wins: the most specific (longest) pattern applies,
    and an Allow beats a Disallow of equal length.
    """

    allow: bool
    pattern: str
    regex: re.Pattern[str]

    @property
    def length(self) -> int:
        return len(self.pattern)

    @classmethod
    def compile(cls, allow: bool, pattern: str) -> "PathRule":
        anchored_end = pattern.endswith("$")
        body = pattern[:-1] if anchored_end else pattern
        expression = "".join(".*" if char == "*" else re.escape(char) for char in body)
        return cls(
            allow=allow,
            pattern=pattern,
            regex=re.compile("^" + expression + ("$" if anchored_end else "")),
        )


def _parse_path_rules(robots_text: str, user_agent: str) -> list[PathRule]:
    """Collect the Allow/Disallow rules that apply to us, wildcards included.

    Groups are matched the way RFC 9309 describes: a record applies if one of its
    User-agent lines is ``*`` or is a prefix of our token. Only rules containing a
    wildcard need to be handled here -- literal prefixes are already correct in
    ``urllib.robotparser`` -- but all of them are compiled so that the
    longest-match rule can be resolved consistently.
    """
    agent_token = user_agent.split("/")[0].lower()
    rules: list[PathRule] = []
    applies = False
    seen_directive = False

    for raw_line in robots_text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        field_name, _, value = line.partition(":")
        field_name = field_name.strip().lower()
        value = value.strip()

        if field_name == "user-agent":
            if seen_directive:  # a new record has started
                applies = False
                seen_directive = False
            token = value.lower()
            if token == "*" or agent_token.startswith(token):
                applies = True
        elif field_name in ("allow", "disallow"):
            seen_directive = True
            if applies and value:
                rules.append(PathRule.compile(allow=field_name == "allow", pattern=value))
    return rules


@dataclass
class AccessPolicy:
    """Per-host access rules assembled from every signal the host publishes."""

    host: str
    robots_text: str
    parser: urllib.robotparser.RobotFileParser
    user_agent: str
    prose_prohibitions: list[str] = field(default_factory=list)
    tdm_reservation: str | None = None
    path_rules: list[PathRule] = field(default_factory=list)

    # -- construction ------------------------------------------------------

    @classmethod
    def from_robots_text(cls, base_url: str, robots_text: str, user_agent: str) -> "AccessPolicy":
        parser = urllib.robotparser.RobotFileParser()
        parser.parse(robots_text.splitlines())
        return cls(
            host=urlparse(base_url).netloc,
            robots_text=robots_text,
            parser=parser,
            user_agent=user_agent,
            prose_prohibitions=cls._scan_prose(robots_text),
            path_rules=_parse_path_rules(robots_text, user_agent),
        )

    def _wildcard_verdict(self, url: str) -> PathRule | None:
        """The winning rule under RFC 9309 longest-match, or None if none apply."""
        parsed = urlparse(url)
        target = parsed.path or "/"
        if parsed.query:
            target += "?" + parsed.query
        matches = [rule for rule in self.path_rules if rule.regex.match(target)]
        if not matches:
            return None
        # Longest pattern wins; Allow breaks a tie, per the specification.
        return max(matches, key=lambda rule: (rule.length, rule.allow))

    @staticmethod
    def _scan_prose(robots_text: str) -> list[str]:
        """Collect prohibition statements written in comment lines.

        These are not directives and no parser honours them, which is precisely
        why they must be read by something. Only ``#`` lines are scanned so that
        a path such as ``Disallow: /no-scraping/`` cannot produce a false match.
        """
        hits: list[str] = []
        for line in robots_text.splitlines():
            stripped = line.strip()
            if not stripped.startswith("#"):
                continue
            comment = stripped.lstrip("#").strip()
            for pattern in TDM_PROHIBITION_PATTERNS:
                if re.search(pattern, comment, flags=re.IGNORECASE):
                    hits.append(comment)
                    break
        return hits

    # -- queries -----------------------------------------------------------

    def crawl_delay(self, default: float) -> float:
        """Delay between requests, taken from robots.txt where the host states one.

        WHY a configured default rather than zero when the host is silent:
        absence of a Crawl-delay is not permission to issue requests as fast as
        the socket allows. The value actually used is returned so the crawl log
        can record whether it came from the host or from our own policy.
        """
        stated = self.parser.crawl_delay(self.user_agent)
        return float(stated) if stated is not None else float(default)

    def crawl_delay_source(self, default: float) -> str:
        stated = self.parser.crawl_delay(self.user_agent)
        if stated is None:
            return f"local default {default}s (host states no Crawl-delay)"
        return f"robots.txt Crawl-delay {stated}s"

    def may_fetch(self, url: str) -> PolicyDecision:
        """Apply every channel in order of authority."""
        if self.prose_prohibitions:
            return PolicyDecision(
                allowed=False,
                reason=(
                    "host prohibits automated dataset creation in robots.txt prose: "
                    + "; ".join(f'"{p}"' for p in self.prose_prohibitions[:3])
                ),
                source="robots-prose",
            )
        if self.tdm_reservation not in (None, "0"):
            return PolicyDecision(
                allowed=False,
                reason=f"host reserves text-and-data-mining rights (tdm-reservation={self.tdm_reservation})",
                source="tdm-meta",
            )
        winner = self._wildcard_verdict(url)
        if winner is not None and not winner.allow:
            return PolicyDecision(
                allowed=False,
                reason=f"robots.txt rule 'Disallow: {winner.pattern}' matches {url}",
                source="robots-directive",
            )
        if not self.parser.can_fetch(self.user_agent, url):
            return PolicyDecision(
                allowed=False,
                reason=f"robots.txt disallows {urlparse(url).path} for User-agent {self.user_agent!r}",
                source="robots-directive",
            )
        return PolicyDecision(allowed=True, reason="permitted by robots.txt", source="allow")

    def describe(self) -> dict[str, object]:
        """Summary for the crawl log and the report's politeness table."""
        return {
            "host": self.host,
            "robots_bytes": len(self.robots_text),
            "prose_prohibitions": self.prose_prohibitions,
            "tdm_reservation": self.tdm_reservation,
        }


def robots_url_for(base_url: str) -> str:
    return urljoin(base_url, "/robots.txt")


def observe_tdm_meta(policy: AccessPolicy, html: str) -> None:
    """Record a ``tdm-reservation`` meta tag seen on a fetched page.

    Mutating the policy from observed pages means a host that declares a
    reservation part-way through a crawl stops the crawl, rather than the
    declaration being noticed only by a human reading the HTML afterwards.
    """
    match = re.search(
        r'<meta[^>]+name=["\']tdm-reservation["\'][^>]*content=["\']([^"\']*)["\']',
        html,
        flags=re.IGNORECASE,
    )
    if match:
        policy.tdm_reservation = match.group(1).strip()


def summarise_decisions(decisions: Sequence[PolicyDecision]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for decision in decisions:
        key = decision.source if decision.allowed else f"blocked:{decision.source}"
        counts[key] = counts.get(key, 0) + 1
    return counts
