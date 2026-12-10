"""The source-level status check (moved from source-highlighter's §6 check): live, deviated, link-only, unreachable,
dead after three failures a day apart, robots.txt never counted, and the stored copy to fall back on."""

import pytest
from conftest import FakeTime, Site
from source_capture import Source

from source_capture import CaptureConfig, check, resolve
from source_capture.cache import Cache
from source_capture.status import FAILURE_SPACING_S
from source_capture.fetch import Fetcher

NOW = 1_800_000_000.0


def at(when: float, tmp_path) -> Fetcher:
    clock = FakeTime(when)
    return Fetcher(Cache(tmp_path / f"scratch-{when}"), clock=clock.clock, sleep=clock.sleep)


@pytest.fixture
def stored(site, tmp_path):
    Site.changing = b"<!doctype html><title>v1</title><p>version one</p>"
    return resolve(f"{site}/changing", CaptureConfig(keep=("html",), root=tmp_path / "store")).source


def test_live_when_the_bytes_are_the_same(stored, tmp_path):
    entry = check(stored, now=NOW)
    assert (entry["status"], entry["why"]) == ("live", "byte-identical to the cited copy (same sha256)")
    assert entry["label"].startswith("live · unchanged since ") and entry["checked_at"] == "2027-01-15T08:00:00Z"
    assert entry["fallback"]["level"] == "html" and entry["links"] == [stored.origin, stored.path]


def test_deviated_when_the_bytes_changed(stored):
    Site.changing = b"<!doctype html><title>v2</title><p>version two</p>"
    entry = check(stored, now=NOW)
    assert entry["status"] == "deviated" and "sha256 no longer matches" in entry["why"]
    assert entry["fallback"]["path"] == stored.path


def test_link_only_when_nothing_was_stored(site):
    entry = check(Source.from_url(f"{site}/page"), now=NOW)
    assert entry["status"] == "link-only" and entry["fallback"] is None and entry["links"] == [f"{site}/page"]


def test_dead_needs_three_failures_spread_over_time(site, tmp_path):
    gone = Source.from_url(f"{site}/gone")

    def check_at(when, previous):
        return check(gone, previous=previous, fetcher=at(when, tmp_path), now=when)

    first = check_at(NOW, None)
    assert first["label"] == "unreachable (1 of 3)" and first["http_status"] == 404 and "HTTP 404" in first["why"]
    assert check_at(NOW + 3600, first)["label"] == "unreachable (1 of 3)"   # a retry an hour later is the same outage
    second = check_at(NOW + FAILURE_SPACING_S, first)
    assert (second["status"], second["label"]) == ("unreachable", "unreachable (2 of 3)")
    third = check_at(NOW + 2 * FAILURE_SPACING_S, second)
    assert (third["status"], third["label"]) == ("dead", "page unreachable")
    assert len(third["failures"]) == 3


def test_robots_refusal_is_not_checked_and_never_counts(site):
    previous = {"failures": ["2026-01-01T00:00:00Z"]}
    entry = check(Source.from_url(f"{site}/private/page"), previous=previous, now=NOW)
    assert (entry["status"], entry["label"]) == ("unreachable", "not checked")
    assert "robots.txt disallows" in entry["why"] and entry["failures"] == previous["failures"]


def test_a_success_clears_the_failure_history(stored):
    entry = check(stored, previous={"failures": ["2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z"]}, now=NOW)
    assert entry["failures"] == []


def test_a_local_file_is_checked_on_disk(tmp_path):
    path = tmp_path / "note.pdf"
    path.write_bytes(b"%PDF-1.4\n%%EOF\n")
    source = Source.from_file(path)
    assert check(source, now=NOW)["status"] == "live"
    path.write_bytes(b"%PDF-1.4\n% changed\n%%EOF\n")
    assert check(source, now=NOW)["status"] == "deviated"
    path.unlink()
    assert check(source, now=NOW)["label"] == "unreachable (1 of 3)"
