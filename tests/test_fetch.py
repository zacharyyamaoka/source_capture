"""The fetcher's refusals and sniffing (moved from markdownify tests/test_core.py with fetch.py), and the robots.txt
agent being an argument now."""

import pytest

from source_capture.cache import Cache
from source_capture.fetch import FetchRefused, Fetcher, media_type_of


def test_refused_hosts_are_never_requested(tmp_path):
    fetcher = Fetcher(Cache(tmp_path))
    for url in ("https://www.mcmaster.com/91251A540/", "https://octopart.com/x", "https://api.nexar.com/y"):
        with pytest.raises(FetchRefused):
            fetcher.fetch(url)
    assert not (tmp_path / "fetches.jsonl").exists()


def test_media_types_are_sniffed_from_the_bytes():
    assert media_type_of("application/octet-stream", b"%PDF-1.7 ...") == "application/pdf"
    assert media_type_of(None, b"\x89PNG\r\n\x1a\n....") == "image/png"
    assert media_type_of(None, b"\xff\xd8\xff\xe0....") == "image/jpeg"
    assert media_type_of("text/html; charset=utf-8", b"<!doctype html>") == "text/html"


def test_robots_agent_is_the_callers(site, tmp_path):
    fetcher = Fetcher(Cache(tmp_path), robots_agent="markdownify", user_agent="markdownify/0.1")
    allowed, why = fetcher.allowed(f"{site}/private/page")
    assert not allowed and why.endswith("for markdownify")
