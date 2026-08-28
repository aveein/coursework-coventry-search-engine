"""Tests for the access-policy and fetching layer.

These assert behaviour the marking criteria name explicitly -- robots.txt is
obeyed, the crawler fails closed, and an unchanged page is not re-fetched -- and
one regression test for a bug that silently emptied the corpus.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from crawler.fetcher import CrawlLog, Fetcher
from crawler.robots import AccessPolicy, RobotsUnavailable

WIKINEWS_ROBOTS = """
User-agent: *
Allow: /w/api.php?action=mobileview&
Disallow: /w/
Disallow: /api/
Disallow: /wiki/Special:
"""

BBC_STYLE_ROBOTS = """
# In short: Please use our site like a human, not a robot.
# - No scraping, crawling, or systematic extraction of content
# - No creating datasets from BBC content
# - No text and data mining (TDM) under Article 4 of the EU Directive

User-agent: *
Disallow: /asset/
"""

PUREPORTAL_ROBOTS = """
User-agent: *
Crawl-delay: 5
Disallow: /*?*format=rss
Disallow: /*?*export=xls
"""

AGENT = "STW7071CEM-coursework/1.0"


def policy(robots_text: str, base: str) -> AccessPolicy:
    return AccessPolicy.from_robots_text(base, robots_text, AGENT)


# -- directives --------------------------------------------------------------


def test_disallowed_path_is_refused():
    wikinews = policy(WIKINEWS_ROBOTS, "https://en.wikinews.org")
    decision = wikinews.may_fetch("https://en.wikinews.org/w/api.php?action=query")
    assert decision.allowed is False
    assert decision.source == "robots-directive"


def test_allowed_path_is_permitted():
    wikinews = policy(WIKINEWS_ROBOTS, "https://en.wikinews.org")
    assert wikinews.may_fetch("https://en.wikinews.org/wiki/Category:Economy_and_business").allowed


def test_wildcard_disallow_blocks_the_export_routes():
    """PurePortal forbids the RSS and XLS query-string routes specifically."""
    pure = policy(PUREPORTAL_ROBOTS, "https://pureportal.coventry.ac.uk")
    blocked = pure.may_fetch(
        "https://pureportal.coventry.ac.uk/en/organisations/x/publications/?format=rss"
    )
    assert blocked.allowed is False
    assert pure.may_fetch("https://pureportal.coventry.ac.uk/en/publications/some-paper/").allowed


# -- crawl delay -------------------------------------------------------------


def test_crawl_delay_is_read_from_robots_not_hardcoded():
    pure = policy(PUREPORTAL_ROBOTS, "https://pureportal.coventry.ac.uk")
    assert pure.crawl_delay(default=1.0) == 5.0
    assert "robots.txt" in pure.crawl_delay_source(default=1.0)


def test_absent_crawl_delay_falls_back_to_the_configured_default():
    """Silence is not permission to go fast."""
    wikinews = policy(WIKINEWS_ROBOTS, "https://en.wikinews.org")
    assert wikinews.crawl_delay(default=1.5) == 1.5
    assert "local default" in wikinews.crawl_delay_source(default=1.5)


# -- prose and TDM signals ---------------------------------------------------


def test_prose_prohibitions_in_comments_are_honoured():
    """The BBC's prohibition is in comment lines that no robots parser reads."""
    bbc = policy(BBC_STYLE_ROBOTS, "https://www.bbc.co.uk")
    decision = bbc.may_fetch("https://www.bbc.co.uk/news")
    assert decision.allowed is False
    assert decision.source == "robots-prose"


def test_an_ordinary_disallow_path_does_not_trigger_a_false_prose_match():
    """A path such as /no-scraping/ must not be mistaken for a policy statement."""
    robots = "User-agent: *\nDisallow: /no-scraping/\n"
    site = policy(robots, "https://example.org")
    assert site.prose_prohibitions == []
    assert site.may_fetch("https://example.org/articles/1").allowed


def test_tdm_reservation_blocks_when_rights_are_reserved():
    site = policy("User-agent: *\n", "https://example.org")
    site.tdm_reservation = "1"
    assert site.may_fetch("https://example.org/a").allowed is False
    site.tdm_reservation = "0"  # PurePortal's value: rights NOT reserved
    assert site.may_fetch("https://example.org/a").allowed


# -- fetcher -----------------------------------------------------------------


class FakeResponse:
    def __init__(self, status_code=200, text="", headers=None):
        self.status_code = status_code
        self.text = text
        self.headers = headers or {}


class FakeSession:
    """Records requests so conditional-header behaviour can be asserted."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.requests: list[tuple[str, dict]] = []
        self.headers: dict[str, str] = {}

    def get(self, url, headers=None, timeout=None):
        self.requests.append((url, dict(headers or {})))
        return self._responses.pop(0)


def make_fetcher(tmp_path: Path, session: FakeSession) -> Fetcher:
    log = CrawlLog(path=tmp_path / "log.jsonl", run_id="test")
    fetcher = Fetcher(
        user_agent=AGENT,
        log=log,
        default_delay=0.0,
        jitter=0.0,
        cache_path=tmp_path / "cache.json",
    )
    fetcher.session = session
    return fetcher


def test_robots_unavailable_fails_closed(tmp_path):
    """Returning True on a failed robots fetch would be crawling blind."""
    session = FakeSession([FakeResponse(status_code=500)])
    fetcher = make_fetcher(tmp_path, session)
    with pytest.raises(RobotsUnavailable):
        fetcher.policy_for("https://example.org")


def test_disallowed_url_is_skipped_without_a_request(tmp_path):
    session = FakeSession([FakeResponse(text=WIKINEWS_ROBOTS)])
    fetcher = make_fetcher(tmp_path, session)
    result = fetcher.get("https://en.wikinews.org/w/api.php", base_url="https://en.wikinews.org")
    assert result.skipped is True
    assert len(session.requests) == 1  # robots.txt only; the article was never requested


def test_conditional_request_returns_the_cached_body_on_304(tmp_path):
    """Regression: storing validators without bodies made every 304 lose a document."""
    robots = FakeResponse(text=WIKINEWS_ROBOTS)
    first = FakeResponse(text="<html>article</html>", headers={"ETag": '"v1"'})
    session = FakeSession([robots, first])
    fetcher = make_fetcher(tmp_path, session)

    url = "https://en.wikinews.org/wiki/Example"
    initial = fetcher.get(url, base_url="https://en.wikinews.org")
    assert initial.ok and initial.text == "<html>article</html>"
    fetcher.save_cache()

    # Second run: a fresh fetcher sharing the cache, and the server says 304.
    session2 = FakeSession([FakeResponse(text=WIKINEWS_ROBOTS), FakeResponse(status_code=304)])
    fetcher2 = make_fetcher(tmp_path, session2)
    repeat = fetcher2.get(url, base_url="https://en.wikinews.org")

    assert repeat.status == 304
    assert repeat.from_cache is True
    assert repeat.ok is True, "a 304 must count as success, not as a missing document"
    assert repeat.text == "<html>article</html>"
    assert session2.requests[1][1].get("If-None-Match") == '"v1"'


def test_403_is_reported_explicitly_rather_than_as_an_empty_page(tmp_path):
    """An empty corpus must never be mistakable for 'this organisation has none'."""
    session = FakeSession([
        FakeResponse(text=PUREPORTAL_ROBOTS),
        FakeResponse(status_code=403, headers={"cf-mitigated": "challenge"}),
    ])
    fetcher = make_fetcher(tmp_path, session)
    result = fetcher.get(
        "https://pureportal.coventry.ac.uk/en/publications/",
        base_url="https://pureportal.coventry.ac.uk",
    )
    assert result.status == 403
    assert result.ok is False
    assert "403" in result.reason


def test_stock_robotparser_misses_wildcards_that_our_layer_catches():
    """Documents the gap the wildcard layer exists to close.

    If a future Python fixes ``RobotFileParser`` this test will fail, which is
    the correct outcome: the finding in the report would no longer hold.
    """
    import urllib.robotparser

    stock = urllib.robotparser.RobotFileParser()
    stock.parse(PUREPORTAL_ROBOTS.splitlines())
    url = "https://pureportal.coventry.ac.uk/en/organisations/x/publications/?format=rss"

    assert stock.can_fetch(AGENT, url) is True, "stock parser unexpectedly honours the wildcard"
    assert policy(PUREPORTAL_ROBOTS, "https://pureportal.coventry.ac.uk").may_fetch(url).allowed is False
