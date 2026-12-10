"""The capture levels against the local site: one browser visit, every level measured, the kept ones kept, the archive
read back and replayed with the network blocked, and the snapshot's word boxes checked against the browser's own
element boxes (an oracle outside the word walk).

Moved from markdownify's tests/test_capture.py with the code (2026-12-10), assertions kept. What stayed in
Markdownify: the assertions on its conversion (document.md, index.json, `markdownify check` on snapshot groundings).
"""

import json

import pytest

pytest.importorskip("playwright")
pytest.importorskip("warcio")
pytest.importorskip("wacz")

from conftest import PAGE, STYLE, Site  # noqa: E402

from source_capture import archive as capture_archive  # noqa: E402
from source_capture import cli  # noqa: E402
from source_capture import levels as capture  # noqa: E402
from source_capture import replay as capture_replay  # noqa: E402
from source_capture import snapshot as capture_snapshot  # noqa: E402
from source_capture.cache import Cache  # noqa: E402
from source_capture.fetch import FetchRefused  # noqa: E402


@pytest.fixture(scope="module")
def captured(site, tmp_path_factory):
    """One capture keeping every level, shared by the tests that read it."""
    root = tmp_path_factory.mktemp("capture")
    cache = Cache(root / "cache")
    out = root / "bundle"
    result = capture.capture(f"{site}/old", tuple(capture.LEVELS), out, cache=cache)
    return result, out, cache


def test_parse_keep():
    assert capture.parse_keep("html") == ("link", "html")
    assert capture.parse_keep("archive,html,snapshot") == ("link", "html", "snapshot", "archive")
    with pytest.raises(ValueError):
        capture.parse_keep("html,video")


def test_every_level_is_measured_and_kept(captured):
    result, out, _cache = captured
    assert [level.name for level in result.levels] == list(capture.LEVELS)
    for level in result.levels:
        assert level.bytes == sum((out / name).stat().st_size for name in level.files), level
        assert level.bytes > 0
    assert (out / "source.html").read_bytes() == PAGE
    assert result.final_url.endswith("/page")
    record = json.loads((out / "source.json").read_text())
    retrieval = record["retrievals"][-1]
    assert retrieval["url"].endswith("/old") and retrieval["final_url"].endswith("/page")
    assert retrieval["capture"]["kept"] == list(capture.LEVELS)
    assert retrieval["capture"]["requests"] >= 5           # redirect hop, page, css, js, png
    table = capture.size_table(result, dry_sizes=False)
    for name in capture.LEVELS:
        assert name in table


def test_archive_holds_every_response(captured):
    result, out, _cache = captured
    assert result.archive_check["ok"], result.archive_check
    records = capture_archive.read_records(out / "source.wacz")
    by_url = {record["url"]: record for record in records}
    page = by_url[result.final_url]
    assert page["body"] == (out / "source.html").read_bytes()
    assert page["payload_digest"].startswith("sha256:") and len(page["payload_digest"]) == 7 + 64
    style = next(record for url, record in by_url.items() if url.endswith("/style.css"))
    assert style["body"] == STYLE                                # stored decoded
    names = {name.lower() for name, _ in style["headers"]}
    assert "content-encoding" not in names and "x-archive-orig-content-encoding" in names
    assert any(url.endswith("/old") and record["status"] == 302 for url, record in by_url.items())
    assert any(url.endswith("/pic.png") for url in by_url)       # the lazy image, loaded by scrolling


def test_archive_replays_offline(captured, site):
    pytest.importorskip("numpy")
    _result, out, _cache = captured
    before = len(Site.hits)
    replayed = capture_replay.replay(out)
    assert len(Site.hits) == before, "replay reached the site"
    assert replayed["misses"] == []
    assert replayed["capture_size"] == replayed["replay_size"]
    assert replayed["changed_share"] < 0.001, replayed


def test_single_renders_offline_from_one_file(captured):
    """The `single` level: SingleFile's second visit, saved as one HTML file that renders with every request off."""
    from playwright.sync_api import sync_playwright

    result, out, _cache = captured
    single = next(level for level in result.levels if level.name == "single")
    assert single.bytes == (out / "single.html").stat().st_size > len(PAGE)
    record = json.loads((out / "source.json").read_text())
    assert record["retrievals"][-1]["capture"]["single"]["tool"].startswith("single-file-cli ")
    requests = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        context.route("**/*", lambda route, request: (requests.append(request.url), route.abort())
                      if not request.url.startswith(("file:", "data:")) else route.continue_())
        page = context.new_page()
        page.goto((out / "single.html").as_uri())
        text = page.inner_text("body")
        margin = page.evaluate("getComputedStyle(document.body).marginLeft")
        image = page.evaluate("[...document.images].map(i => [i.src.slice(0, 15), i.naturalWidth])")
        browser.close()
    assert requests == []
    assert "Rated torque" in text and "Peak torque" in text
    assert margin == "24px"                                  # /style.css, inlined
    assert image == [["data:image/png;", 2]]                 # /pic.png, inlined


def test_snapshot_boxes_sit_inside_the_browsers_element_boxes(captured):
    """Oracle: the browser's own getBoundingClientRect of each table cell, from a separate page load. (In Markdownify
    the same oracle grades the converter words' boxes; here it grades the measured words themselves.)"""
    from playwright.sync_api import sync_playwright

    result, out, _cache = captured
    snapshot = json.loads((out / capture_snapshot.WORDS_NAME).read_text())
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.goto(result.final_url)
        cells = page.evaluate("""() => [...document.querySelectorAll('#specs td, #specs th')].map(cell => {
            const r = cell.getBoundingClientRect(); return [cell.textContent.trim(), r.left, r.top, r.right, r.bottom]; })""")
        browser.close()
    width, height = snapshot["width"], snapshot["height"]
    boxed = {}
    for text, _xpath, _ordinal, *box in snapshot["words"]:
        boxed.setdefault(text, []).append(box[:4])
    for text, *rect in cells:
        x0, y0, x1, y1 = rect[0] / width, rect[1] / height, rect[2] / width, rect[3] / height
        for token in text.split():
            assert any(x0 <= box[0] and box[2] <= x1 and y0 <= box[1] and box[3] <= y1 for box in boxed[token]), (token, rect)


def test_dry_sizes_keeps_nothing(site, tmp_path):
    cache = Cache(tmp_path / "cache")
    out = tmp_path / "bundle"
    result = capture.capture(f"{site}/page", ("html",), out, dry_sizes=True, cache=cache)
    assert result.directory is None and not out.exists()
    assert not any((tmp_path / "cache" / "bundles").iterdir())
    assert not list((tmp_path / "cache").glob(".capture-*"))
    assert all(level.bytes > 0 for level in result.levels)


def test_keep_html_only_deletes_the_rest(site, tmp_path):
    cache = Cache(tmp_path / "cache")
    result = capture.capture(f"{site}/page", ("html",), cache=cache)
    files = {path.name for path in result.directory.iterdir()}
    assert {"source.html", "source.json"} <= files
    assert not files & {"snapshot.jpg", "snapshot.json", "snapshot.pdf", "single.html", "source.wacz"}
    single = next(level for level in result.levels if level.name == "single")
    assert single.bytes is None                              # a second visit, made only when kept
    assert "not built" in capture.size_table(result, dry_sizes=False)


def test_link_and_archive_without_html(site, tmp_path):
    cache = Cache(tmp_path / "cache")
    result = capture.capture(f"{site}/page", ("archive",), cache=cache)
    files = {path.name for path in result.directory.iterdir()}
    assert files == {"source.json", "source.wacz"}
    assert not cache.has(result.sha256)     # an archive is not a source.<ext>


def test_a_page_that_navigates_itself_is_captured_where_it_ends(site, tmp_path):
    """eRob's page replaces itself after load: the html level is the document on screen, not the first one."""
    cache = Cache(tmp_path / "cache")
    result = capture.capture(f"{site}/hop", ("html",), cache=cache)
    assert result.final_url.endswith("/page")
    assert (result.directory / "source.html").read_bytes() == PAGE


def test_robots_and_refused_hosts_stop_the_visit(site, tmp_path):
    cache = Cache(tmp_path / "cache")
    before = len(Site.hits)
    with pytest.raises(FetchRefused, match="disallows"):
        capture.capture(f"{site}/private/page", cache=cache)
    with pytest.raises(FetchRefused, match="McMaster"):
        capture.capture("https://www.mcmaster.com/91251A540/", cache=cache)
    assert [hit for hit in Site.hits[before:] if hit != "/robots.txt"] == []


def test_a_delivered_word_counter_flags_a_page_built_by_js(site, tmp_path):
    """The one converter-shaped hook: Markdownify passes its visible-word count of source.html."""
    result = capture.capture(f"{site}/page", ("html",), cache=Cache(tmp_path / "cache"), delivered_words=lambda path: 1)
    assert any("builds itself with JS" in warning for warning in result.warnings)
    record = json.loads((result.directory / "source.json").read_text())
    assert record["retrievals"][-1]["capture"]["delivered_words"] == 1


def test_cli_prints_the_size_table(site, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SOURCE_CAPTURE_CACHE", str(tmp_path / "cache"))
    status = cli.main([f"{site}/page", "--dry-sizes"])
    output = capsys.readouterr().out
    assert status == 0
    assert "level" in output and "archive check PASS" in output and "nothing kept (--dry-sizes)" in output
    for name in capture.LEVELS:
        assert f"\n{name}" in output


def test_cli_help_says_when_single_makes_a_second_visit(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    help_text = " ".join(capsys.readouterr().out.split())
    assert "single" in help_text and "second visit" in help_text, help_text
    assert "--dry-sizes" in help_text.split("second visit", 1)[1][:200], help_text
