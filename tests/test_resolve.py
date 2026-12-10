"""Local first, live as the fallback, and never silently: the resolver against the local site."""

import json
import pathlib

import pytest
from conftest import PAGE, PDF, Site
from source_capture import Source

from source_capture import CaptureConfig, Unavailable, resolve
from source_capture.resolver import BrowserUnavailable, browser_available

HTML_ONLY = ("html",)


def hits_since(before: int) -> list[str]:
    return [hit for hit in Site.hits[before:] if hit != "/robots.txt"]


def test_live_then_stored_with_no_second_request(site, tmp_path):
    config = CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store")
    first = resolve(Source.from_url(f"{site}/page", title="AK80-9"), config)
    assert first.where == "live" and first.source.is_saved and first.source.title == "AK80-9"
    assert pathlib.Path(first.source.path).read_bytes() == PAGE
    before = len(Site.hits)
    second = resolve(Source.from_url(f"{site}/page"), config)
    assert second.where == "stored" and second.source.sha256 == first.source.sha256
    assert hits_since(before) == []                          # local first: the site is not asked again


def test_refresh_asks_live_even_when_stored(site, tmp_path):
    config = CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store")
    resolve(f"{site}/page", config)
    before = len(Site.hits)
    again = resolve(f"{site}/page", CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store", refresh=True))
    assert again.where == "live" and hits_since(before) == ["/page"]


def test_out_receives_the_copy_and_is_searched_first(site, tmp_path):
    out = tmp_path / "here"
    resolved = resolve(f"{site}/page", CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store", out=out))
    assert resolved.directory == out and (out / "source.html").read_bytes() == PAGE and (out / "source.json").is_file()
    assert Source.from_bundle(out).sha256 == resolved.source.sha256
    again = resolve(f"{site}/page", CaptureConfig(keep=HTML_ONLY, root=tmp_path / "other-store", out=out, offline=True))
    assert again.where == "stored" and again.directory == out


def test_a_pdf_is_its_own_bytes(site, tmp_path):
    resolved = resolve(f"{site}/doc.pdf", CaptureConfig(root=tmp_path / "store"))   # default keep: html,snapshot
    assert resolved.source.kind == "pdf" and resolved.missing == ()
    assert pathlib.Path(resolved.source.path).read_bytes() == PDF


def test_a_local_file_is_read_in_place(tmp_path):
    path = tmp_path / "doc.pdf"
    path.write_bytes(PDF)
    resolved = resolve(str(path))
    assert resolved.where == "file" and resolved.source.path == str(path.resolve()) and resolved.directory is None


def test_a_saved_source_is_returned_as_is(tmp_path):
    path = tmp_path / "doc.pdf"
    path.write_bytes(PDF)
    saved = Source.from_file(path)
    assert resolve(saved).source is saved


def test_unavailable_says_every_place_it_tried(site, tmp_path):
    with pytest.raises(Unavailable) as gone:
        resolve(f"{site}/missing", CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store"))
    message = str(gone.value)
    assert "stored copy: none under" in message and "live:" in message and "HTTP 404" in message
    assert [where for where, _ in gone.value.tried] == ["stored copy", "live"]
    assert not gone.value.refused
    with pytest.raises(Unavailable, match="robots.txt disallows") as refused:
        resolve(f"{site}/private/x", CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store"))
    assert refused.value.refused
    with pytest.raises(Unavailable, match="not asked \\(offline\\)"):
        resolve(f"{site}/page", CaptureConfig(keep=HTML_ONLY, root=tmp_path / "empty", offline=True))
    with pytest.raises(Unavailable, match="does not exist"):
        resolve(str(tmp_path / "nope.pdf"))


def test_a_partial_copy_is_served_with_what_is_missing_when_live_fails(site, tmp_path):
    """Stored html but snapshot asked for, and the live page gone: the stored bytes, `missing` and the why."""
    store = tmp_path / "store"
    url = f"{site}/changing"
    resolve(url, CaptureConfig(keep=HTML_ONLY, root=store))
    record_path = next(store.glob("bundles/*/source.json"))
    record = json.loads(record_path.read_text())
    record["retrievals"][0]["url"] = f"{site}/missing"        # the same bytes, as if cited from a page now gone
    record_path.write_text(json.dumps(record))
    resolved = resolve(f"{site}/missing", CaptureConfig(keep=("html", "snapshot"), root=store))
    assert resolved.where == "stored" and resolved.missing == ("snapshot",)
    assert any("HTTP 404" in note or "browser" in note for note in resolved.notes), resolved.notes


def test_browser_levels_without_the_extra_raise_an_import_error(site, tmp_path, monkeypatch):
    monkeypatch.setattr("source_capture.resolver.browser_available", lambda: False)
    with pytest.raises(BrowserUnavailable, match="source-capture\\[capture\\]"):
        resolve(f"{site}/page", CaptureConfig(keep=("html", "snapshot"), root=tmp_path / "store"))
    assert issubclass(BrowserUnavailable, ImportError)


@pytest.mark.skipif(not browser_available(), reason="the capture extra is not installed")
def test_browser_levels_through_the_resolver(site, tmp_path):
    resolved = resolve(f"{site}/page", CaptureConfig(keep=("html", "snapshot"), root=tmp_path / "store"))
    assert resolved.where == "live" and resolved.captured is not None and resolved.missing == ()
    assert set(resolved.source.stored) == {"snapshot"}
    before = len(Site.hits)
    again = resolve(f"{site}/page", CaptureConfig(keep=("html", "snapshot"), root=tmp_path / "store"))
    assert again.where == "stored" and hits_since(before) == []
