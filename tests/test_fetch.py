"""The fetcher's refusals and sniffing (moved from markdownify tests/test_core.py with fetch.py), and the robots.txt
agent being an argument now."""

import pytest

from source_capture.cache import Cache
from source_capture.fetch import DISCOVERY_MEDIA_TYPES, FetchError, FetchRefused, Fetcher, media_type_of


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


def test_discovery_media_types_are_sniffed_from_the_bytes():
    assert media_type_of("application/octet-stream", b"ISO-10303-21;\nHEADER;") == "model/step"
    assert media_type_of(None, b"PK\x03\x04....") == "application/zip"
    assert media_type_of("application/json; charset=utf-8", b'{"products": []}') == "application/json"
    assert media_type_of("text/xml", b"<?xml version='1.0'?><urlset/>") == "text/xml"
    assert media_type_of(None, b"<?xml version='1.0'?><urlset/>") == "application/xml"


def test_a_plain_fetcher_still_keeps_only_citable_types(site, tmp_path):
    with pytest.raises(FetchError, match="model/step"):
        Fetcher(Cache(tmp_path)).fetch(f"{site}/part.step")


def test_a_discovery_fetcher_keeps_a_step_file_by_sha256(site, tmp_path):
    cache = Cache(tmp_path)
    fetched = Fetcher(cache, media_types=DISCOVERY_MEDIA_TYPES).fetch(f"{site}/part.step")
    assert fetched.media_type == "model/step"
    assert cache.source_path(fetched.sha256).name == "source.step"
    assert cache.read(fetched.sha256).startswith(b"ISO-10303-21")


def test_a_bundle_written_without_retrievals_gets_its_first_one(tmp_path):
    import json
    cache = Cache(tmp_path)
    sha = cache.put(b"%PDF-1.4 x", "application/pdf", {"url": "https://example.com/a.pdf"})
    meta_path = cache.bundle_dir(sha) / "source.json"
    meta_path.write_text(json.dumps({"sha256": sha, "media_type": "application/pdf"}))  # another tool's record
    cache.put(b"%PDF-1.4 x", "application/pdf", {"url": "https://example.com/b.pdf"})
    meta = json.loads(meta_path.read_text())
    assert [r["url"] for r in meta["retrievals"]] == ["https://example.com/b.pdf"]
    assert meta["sha256"] == sha and cache.latest_retrieval("https://example.com/b.pdf")[0] == sha


def test_a_json_answer_is_kept_beside_its_record_never_over_it(tmp_path):
    """A JSON body stored as source.json would be overwritten by the bundle's own record (source.json)."""
    cache = Cache(tmp_path)
    sha = cache.put(b'{"license": {"spdx_id": "Apache-2.0"}}', "application/json", {"url": "https://api.example/x"})
    assert cache.source_path(sha).name == "source.data.json"
    assert cache.read(sha).startswith(b'{"license"')
