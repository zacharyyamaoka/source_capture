"""The API gate: one test per promise in the README's `## API`, each calling the package exactly as a user would
(public imports and the installed `source-capture` command only) against the repo's fixtures and the local
`http.server` site in conftest.py. Nothing here touches the network.

Read top to bottom it is the API: Source, the selectors, CaptureConfig, capture() local first, check(), the CLI, and
the stdlib-only core. Deeper behaviour (archive replay, word boxes, polite throttling) lives in the other test files.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tomllib
import types

import pytest
from conftest import PAGE, PDF, Site

from source_capture import (
    BrowserUnavailable,
    CaptureConfig,
    Css,
    LEVELS,
    Note,
    Page,
    PageBox,
    Source,
    TableCell,
    TextPosition,
    TextQuote,
    Unavailable,
    Unconvertible,
    XPath,
    as_selector,
    capture,
    check,
    fallback,
    from_location,
    parse,
    size_table,
)

REPO = pathlib.Path(__file__).resolve().parents[1]
FIXTURES = REPO / "tests" / "fixtures"
DATASHEET_PDF = FIXTURES / "j60-joint.pdf"
SHOP_PAGE = FIXTURES / "cubemars-ak80-9.html"
CLI = pathlib.Path(sys.executable).parent / "source-capture"
HTML_ONLY = ("html",)


def requests_since(before: int) -> list[str]:
    """What the local site was asked for after `before`, robots.txt aside."""
    return [path for path in Site.hits[before:] if path != "/robots.txt"]


def has_browser_extra() -> bool:
    try:
        import PIL  # noqa: F401
        import playwright.sync_api  # noqa: F401
        import wacz  # noqa: F401
        import warcio  # noqa: F401
    except ImportError:
        return False
    return True


needs_browser = pytest.mark.skipif(not has_browser_extra(), reason="the capture extra is not installed")


def run_cli(*arguments: str, cache: pathlib.Path) -> subprocess.CompletedProcess:
    environment = {**os.environ, "SOURCE_CAPTURE_CACHE": str(cache)}
    return subprocess.run([str(CLI), *arguments], capture_output=True, text=True, env=environment, timeout=180)


# --- Source: one type, many entry points --------------------------------------------------------------------------


def test_from_url_is_link_only_no_network(site):
    """Source.from_url(url) is a link: no bytes, no sha256, kind guessed from the URL, and no request made."""
    before = len(Site.hits)
    page, datasheet = Source.from_url(f"{site}/page", title="AK80-9"), Source.from_url(f"{site}/doc.pdf")
    assert (page.kind, page.sha256, page.path, page.is_saved, page.title) == ("html", None, None, False, "AK80-9")
    assert datasheet.kind == "pdf"
    assert Site.hits[before:] == []
    with pytest.raises(ValueError):
        Source.from_url("ftp://example.com/x")


def test_from_file_is_saved_as_itself_with_its_kind_sniffed_from_the_bytes(tmp_path):
    """Source.from_file(path) reads and hashes the file in place; the kind comes from the bytes, not the name."""
    datasheet = Source.from_file(DATASHEET_PDF)
    assert (datasheet.kind, datasheet.media_type, datasheet.path) == ("pdf", "application/pdf", str(DATASHEET_PDF))
    assert datasheet.read_bytes() == DATASHEET_PDF.read_bytes() and datasheet.title == "j60-joint"
    misnamed = tmp_path / "datasheet.html"
    misnamed.write_bytes(DATASHEET_PDF.read_bytes())
    assert Source.from_file(misnamed).kind == "pdf"


def test_from_text_is_content_addressed(tmp_path, monkeypatch):
    """Source.from_text(text) saves the text once by its sha256: the same text is the same file and the same id."""
    monkeypatch.setenv("SOURCE_MSGS_CACHE", str(tmp_path / "texts"))
    first, again = Source.from_text("# AK80-9\nRated torque 9 Nm"), Source.from_text("# AK80-9\nRated torque 9 Nm")
    assert first.path == again.path and first.id == again.id == first.sha256
    assert first.kind == "text" and first.text() == "# AK80-9\nRated torque 9 Nm"
    assert pathlib.Path(first.path).parent == tmp_path / "texts"


def test_id_is_the_bytes_sha256_or_for_a_link_the_origins():
    """Source.id is the sha256 of the saved bytes; a link's id is the sha256 of its origin, so it differs per URL."""
    import hashlib

    datasheet = Source.from_file(DATASHEET_PDF)
    assert datasheet.id == hashlib.sha256(DATASHEET_PDF.read_bytes()).hexdigest()
    link = Source.from_url("https://example.com/a")
    assert link.id == hashlib.sha256(b"https://example.com/a").hexdigest() != Source.from_url("https://example.com/b").id


def test_to_dict_and_from_dict_round_trip_as_a_contract_reference():
    """to_dict() is JSON-ready (CONTRACT §5 `source`, html bytes under stored.html) and from_dict() reads it back equal."""
    page = Source.from_file(SHOP_PAGE)
    data = json.loads(json.dumps(page.to_dict()))
    assert data["url"] == str(SHOP_PAGE) and data["stored"]["html"] == str(SHOP_PAGE) and data["sha256"] == page.sha256
    assert Source.from_dict(data) == page
    link = Source.from_url("https://example.com/a")
    assert Source.from_dict(link.to_dict()) == link


def test_source_is_frozen_and_validates_its_fields():
    """A Source is immutable and hashable, and refuses an unknown kind or a sha256 without saved bytes."""
    datasheet = Source.from_file(DATASHEET_PDF)
    with pytest.raises(AttributeError):
        datasheet.title = "other"
    assert {datasheet, Source.from_file(DATASHEET_PDF)} == {datasheet}
    with pytest.raises(ValueError):
        Source(origin="https://example.com/", kind="video", media_type="video/mp4")
    with pytest.raises(ValueError):
        Source(origin="https://example.com/", kind="html", media_type="text/html", sha256="0" * 64)


def test_from_bundle_reads_a_folder_capture_wrote(site, tmp_path):
    """Source.from_bundle(dir) reads a folder that capture(..., out=dir) wrote (source.json + source.<ext>)."""
    out = tmp_path / "bundle"
    written = capture(Source.from_url(f"{site}/page"), CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store", out=out))
    read = Source.from_bundle(out)
    assert (read.sha256, read.path, read.kind) == (written.source.sha256, str(out / "source.html"), "html")
    assert read.read_bytes() == PAGE


def test_capture_method_returns_the_saved_source_so_it_chains(site, tmp_path):
    """Source.capture(config) returns the saved Source (not a Resolved), and a saved Source captures as itself."""
    saved = Source.from_url(f"{site}/page").capture(CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store"))
    assert isinstance(saved, Source) and saved.is_saved and saved.read_bytes() == PAGE
    assert saved.capture() is saved
    by_keywords = Source.from_url(f"{site}/page").capture(keep=HTML_ONLY, root=tmp_path / "store", offline=True)
    assert by_keywords.sha256 == saved.sha256


def test_highlight_is_a_thin_lazy_hand_off_to_source_highlighter(monkeypatch):
    """Source.highlight(locations, style) is exactly source_highlighter.highlight(source, locations, style)."""
    calls = []
    stand_in = types.ModuleType("source_highlighter")
    stand_in.highlight = lambda source, locations, style=None, **options: calls.append((source, locations, style, options)) or "Highlighted"
    monkeypatch.setitem(sys.modules, "source_highlighter", stand_in)
    datasheet = Source.from_file(DATASHEET_PDF)
    assert datasheet.highlight("page=1&xywh=percent:1,1,5,5", "box", color="red") == "Highlighted"
    assert calls == [(datasheet, "page=1&xywh=percent:1,1,5,5", "box", {"color": "red"})]


def test_highlight_without_source_highlighter_names_the_install(monkeypatch):
    """Without source-highlighter installed, Source.highlight() raises ImportError naming the pip install."""
    monkeypatch.setitem(sys.modules, "source_highlighter", None)
    with pytest.raises(ImportError, match="pip install 'source-highlighter"):
        Source.from_file(DATASHEET_PDF).highlight("page=1")


# --- Selectors: an address into a source ---------------------------------------------------------------------------

EVERY_SELECTOR = [
    PageBox(2, 0.61, 0.40, 0.07, 0.02, label="rated torque"),
    Page(3),
    TextQuote("9 Nm", prefix="torque ", suffix=" at", page=1),
    TextPosition(10, 24, id="q1"),
    XPath("//table[@id='specs']/tr[2]/td[2]"),
    Css("#specs td:nth-child(2)"),
    TableCell(row=2, col=1, table=1),
    Note(heading="Specs", block="rated"),
]


@pytest.mark.parametrize("selector", EVERY_SELECTOR, ids=lambda selector: type(selector).__name__)
def test_every_selector_round_trips_through_its_compact_string(selector):
    """selector.compact() is one line, and parse() of it gives the same selector back."""
    compact = selector.compact()
    assert "\n" not in compact and parse(compact) == selector


def test_parse_reads_the_readme_page_box():
    """parse("page=2&xywh=percent:61,40,7,2") == PageBox(2, 0.61, 0.40, 0.07, 0.02), and compact() writes it back."""
    box = parse("page=2&xywh=percent:61,40,7,2")
    assert box == PageBox(2, 0.61, 0.40, 0.07, 0.02)
    assert box.compact() == "page=2&xywh=percent:61,40,7,2"


def test_to_location_converts_per_kind_and_says_why_it_cannot():
    """to_location(kind) gives the CONTRACT §2 dict for that kind; what cannot address it raises Unconvertible."""
    assert PageBox(1, 0.1, 0.2, 0.3, 0.4).to_location("pdf") == {"page": 1, "box": [0.1, 0.2, 0.4, 0.6]}
    assert TextQuote("9 Nm").to_location("html") == {"html": {"text_quote": {"exact": "9 Nm"}}}
    assert TextQuote("9", prefix="torque ").to_location("text", text="Rated torque 9 Nm") == {"text": {"start": 13, "end": 14}}
    with pytest.raises(Unconvertible, match="image has no text"):
        TextQuote("9 Nm").to_location("image")


def test_from_location_and_as_selector_read_back_what_to_location_wrote():
    """from_location(dict) inverts to_location; as_selector takes a selector, a compact string or a dict."""
    for selector in (PageBox(1, 0.1, 0.2, 0.3, 0.4), TextPosition(3, 9), TextQuote("9 Nm", page=2)):
        assert from_location(selector.to_location("pdf" if isinstance(selector, PageBox) else "text")) == selector
    assert as_selector("char=3,9") == TextPosition(3, 9)
    assert as_selector(Page(1)) == Page(1)
    assert as_selector({"page": 1}) == {"page": 1}
    with pytest.raises(ValueError):
        parse("nonsense")


def test_selectors_refuse_impossible_addresses():
    """A box off the page, page 0 or an empty quote is refused at construction (ValueError), never stored."""
    for build in (lambda: PageBox(1, 0.9, 0.0, 0.2, 0.1), lambda: Page(0), lambda: TextQuote("  "),
                  lambda: TextPosition(5, 5)):
        with pytest.raises(ValueError):
            build()


# --- CaptureConfig: what to keep and where --------------------------------------------------------------------------


def test_capture_config_always_keeps_link_and_refuses_unknown_levels(tmp_path):
    """CaptureConfig(keep) orders levels canonically, always adds link, refuses unknown levels and refresh+offline."""
    config = CaptureConfig(keep=("snapshot", "html"), out=str(tmp_path / "out"))
    assert config.keep == ("link", "html", "snapshot") and config.out == tmp_path / "out" and config.needs_browser
    assert not CaptureConfig(keep=HTML_ONLY).needs_browser
    assert LEVELS == ("link", "html", "snapshot", "pdf", "single", "archive")
    with pytest.raises(ValueError, match="unknown level video"):
        CaptureConfig(keep=("video",))
    with pytest.raises(ValueError, match="contradict"):
        CaptureConfig(refresh=True, offline=True)


# --- capture(source, config): local first, live as the fallback ------------------------------------------------------


def test_capture_is_local_first_a_stored_copy_makes_no_request(site, tmp_path):
    """capture() fetches live once and stores it; the next capture of the same URL is served stored, no request."""
    config = CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store")
    first = capture(Source.from_url(f"{site}/page", title="AK80-9"), config)
    assert first.where == "live" and first.source.read_bytes() == PAGE and first.source.title == "AK80-9"
    before = len(Site.hits)
    again = capture(Source.from_url(f"{site}/page"), config)
    assert again.where == "stored" and again.source.sha256 == first.source.sha256
    assert requests_since(before) == []


def test_capture_reads_a_saved_source_and_a_local_file_in_place(tmp_path):
    """A saved Source resolves as "saved" (itself), a local path as "file", with no copy made."""
    saved = Source.from_file(DATASHEET_PDF)
    assert capture(saved).where == "saved" and capture(saved).source is saved
    from_path = capture(Source.from_url(str(DATASHEET_PDF)))
    assert from_path.where == "file" and from_path.source.path == str(DATASHEET_PDF) and from_path.directory is None


def test_capture_refresh_asks_live_and_offline_never_does(site, tmp_path):
    """CaptureConfig(refresh=True) asks live even when stored; offline=True never asks (Unavailable if nothing held)."""
    store = tmp_path / "store"
    capture(Source.from_url(f"{site}/page"), CaptureConfig(keep=HTML_ONLY, root=store))
    before = len(Site.hits)
    assert capture(Source.from_url(f"{site}/page"), CaptureConfig(keep=HTML_ONLY, root=store, refresh=True)).where == "live"
    assert requests_since(before) == ["/page"]
    before = len(Site.hits)
    with pytest.raises(Unavailable, match="not asked \\(offline\\)"):
        capture(Source.from_url(f"{site}/doc.pdf"), CaptureConfig(keep=HTML_ONLY, root=store, offline=True))
    assert Site.hits[before:] == []


def test_capture_out_receives_the_kept_levels_and_is_searched_first(site, tmp_path):
    """CaptureConfig(out=DIR) writes the copy there, and a later capture finds it there before any store."""
    out = tmp_path / "here"
    written = capture(Source.from_url(f"{site}/page"), CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store", out=out))
    assert written.directory == out and (out / "source.html").read_bytes() == PAGE and (out / "source.json").is_file()
    found = capture(Source.from_url(f"{site}/page"),
                    CaptureConfig(keep=HTML_ONLY, root=tmp_path / "an-empty-store", out=out, offline=True))
    assert found.where == "stored" and found.directory == out


def test_a_pdf_or_image_has_one_level_its_own_bytes(site, tmp_path):
    """A PDF behind a URL is kept as its own bytes; browser levels asked for are not missing for it."""
    resolved = capture(Source.from_url(f"{site}/doc.pdf"), CaptureConfig(keep=("html", "snapshot"), root=tmp_path / "store"))
    assert resolved.source.kind == "pdf" and resolved.source.read_bytes() == PDF and resolved.missing == ()


def test_unavailable_lists_every_place_tried_and_whether_live_was_refused(site, tmp_path):
    """Nothing found raises Unavailable: .tried names each place and why; .refused is True only when live was not asked."""
    with pytest.raises(Unavailable) as gone:
        capture(Source.from_url(f"{site}/missing"), CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store"))
    assert [where for where, _why in gone.value.tried] == ["stored copy", "live"] and "HTTP 404" in str(gone.value)
    assert gone.value.refused is False
    with pytest.raises(Unavailable, match="robots.txt disallows") as robots:
        capture(Source.from_url(f"{site}/private/x"), CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store"))
    assert robots.value.refused is True
    with pytest.raises(Unavailable, match="does not exist"):
        capture(Source.from_url(str(tmp_path / "gone.pdf")))


def test_refused_hosts_are_never_fetched(tmp_path):
    """McMaster-Carr and Octopart are never asked: Unavailable(refused=True) before any network."""
    with pytest.raises(Unavailable) as refused:
        capture(Source.from_url("https://www.mcmaster.com/91251A540/"), CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store"))
    assert refused.value.refused is True


def test_browser_levels_without_the_capture_extra_raise_browser_unavailable(site, tmp_path, monkeypatch):
    """keep beyond html with no `capture` extra raises BrowserUnavailable (an ImportError naming the extra)."""
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    with pytest.raises(BrowserUnavailable, match="source-capture\\[capture\\]"):
        capture(Source.from_url(f"{site}/page"), CaptureConfig(keep=("html", "snapshot"), root=tmp_path / "store"))
    assert issubclass(BrowserUnavailable, ImportError)


@needs_browser
def test_browser_levels_are_kept_and_size_table_prices_every_level(site, tmp_path):
    """keep=("html","snapshot") makes one browser visit: those kept, the rest deleted, every level's size measured."""
    out = tmp_path / "bundle"
    resolved = capture(Source.from_url(f"{site}/page"), CaptureConfig(keep=("html", "snapshot"), root=tmp_path / "store", out=out))
    assert resolved.where == "live" and resolved.missing == () and set(resolved.source.stored) == {"snapshot"}
    assert (out / "snapshot.jpg").is_file() and (out / "snapshot.json").is_file() and not (out / "snapshot.pdf").exists()
    table = size_table(resolved.captured, dry_sizes=False)
    for level in LEVELS:
        assert f"\n{level}" in "\n" + table
    assert "kept link, html, snapshot" in table


# --- check(): is it still there, still the same bytes ----------------------------------------------------------------


def test_check_says_live_deviated_or_link_only(site, tmp_path):
    """check(source) is live when the sha256 matches, deviated when the bytes changed, link-only with nothing stored."""
    Site.changing = b"<!doctype html><title>v1</title><p>version one</p>"
    stored = capture(Source.from_url(f"{site}/changing"), CaptureConfig(keep=HTML_ONLY, root=tmp_path / "store")).source
    assert check(stored)["status"] == "live"
    Site.changing = b"<!doctype html><title>v2</title><p>version two</p>"
    changed = check(stored)
    assert changed["status"] == "deviated" and changed["fallback"] == {"level": "html", "path": stored.path}
    assert changed["links"] == [stored.origin, stored.path]
    assert check(Source.from_url(f"{site}/changing"))["status"] == "link-only"
    Site.changing = b"<!doctype html><title>v1</title><p>version one</p>"


def test_check_is_dead_only_after_three_failures_a_day_apart(site):
    """Failures count toward dead only a day apart; robots.txt refusals are "not checked" and never count."""
    gone, day = Source.from_url(f"{site}/missing"), 24 * 3600
    first = check(gone, now=1_800_000_000.0)
    same_day = check(gone, previous=first, now=1_800_000_000.0 + 3600)
    assert (first["label"], same_day["label"]) == ("unreachable (1 of 3)", "unreachable (1 of 3)")
    second = check(gone, previous=same_day, now=1_800_000_000.0 + day)
    third = check(gone, previous=second, now=1_800_000_000.0 + 2 * day)
    assert third["status"] == "dead"
    refused = check(Source.from_url(f"{site}/private/x"), previous=second)
    assert refused["label"] == "not checked" and refused["failures"] == second["failures"]


def test_fallback_is_the_best_stored_copy():
    """fallback(source) is (level, path) of the best stored copy — html → snapshot → archive → pdf — or its own bytes."""
    assert fallback(Source.from_file(SHOP_PAGE)) == ("html", str(SHOP_PAGE))
    assert fallback(Source.from_file(DATASHEET_PDF)) == ("pdf", str(DATASHEET_PDF))
    assert fallback(Source.from_url("https://example.com/")) is None


# --- the CLI ----------------------------------------------------------------------------------------------------------


def test_cli_saves_a_url_into_out_and_prints_what_it_holds(site, tmp_path):
    """`source-capture URL --keep html --out DIR` saves into DIR and prints each held level's size; exit 0."""
    out = tmp_path / "bundle"
    result = run_cli(f"{site}/page", "--keep", "html", "--out", str(out), cache=tmp_path / "cache")
    assert result.returncode == 0, result.stderr
    assert (out / "source.html").read_bytes() == PAGE
    assert "(live)" in result.stdout and "source.html" in result.stdout and "held " in result.stdout
    again = run_cli(f"{site}/page", "--keep", "html", "--out", str(out), "--offline", cache=tmp_path / "cache")
    assert again.returncode == 0 and "(stored)" in again.stdout


def test_cli_offline_with_nothing_stored_fails_and_says_where_it_looked(site, tmp_path):
    """`source-capture URL --offline` with no stored copy exits 1 and prints every place it tried."""
    result = run_cli(f"{site}/page", "--keep", "html", "--offline", cache=tmp_path / "empty")
    assert result.returncode == 1 and "stored copy: none under" in result.stderr and "not asked (offline)" in result.stderr


def test_cli_check_prints_the_status_as_json(site, tmp_path):
    """`source-capture check DIR|PATH|URL` prints the check() entry as JSON (live for an unchanged local file)."""
    result = run_cli("check", str(DATASHEET_PDF), cache=tmp_path / "cache")
    assert result.returncode == 0, result.stderr
    entry = json.loads(result.stdout)
    assert entry["status"] == "live" and entry["fallback"]["level"] == "pdf"


@needs_browser
def test_cli_dry_sizes_measures_every_level_and_keeps_nothing(site, tmp_path):
    """`source-capture URL --dry-sizes` prints every level's measured size and keeps none of them."""
    result = run_cli(f"{site}/page", "--dry-sizes", cache=tmp_path / "cache")
    assert result.returncode == 0, result.stderr
    assert "nothing kept (--dry-sizes)" in result.stdout
    for level in LEVELS:
        assert f"\n{level}" in result.stdout
    assert not list((tmp_path / "cache").glob("bundles/*/snapshot.jpg"))


# --- the core install ---------------------------------------------------------------------------------------------------


def test_core_declares_no_dependencies_and_imports_only_the_stdlib():
    """pyproject's core dependencies are empty, and Source, selectors, capture of a file and check load only the stdlib."""
    assert tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["dependencies"] == []
    program = f"""
import json, sys
sys.path.insert(0, {str(REPO / "src")!r})
before = set(sys.modules)
from source_capture import CaptureConfig, Source, capture, check, from_location, parse, size_table
saved = capture(Source.from_url({str(DATASHEET_PDF)!r}), CaptureConfig(keep=("html",))).source
assert check(saved)["status"] == "live"
assert from_location(parse("page=1&xywh=percent:1,1,5,5").to_location("pdf")).page == 1
loaded = {{name.split(".")[0] for name in set(sys.modules) - before}}
print(json.dumps(sorted(loaded - set(sys.stdlib_module_names) - {{"source_capture"}})))
"""
    output = subprocess.run([sys.executable, "-I", "-c", program], capture_output=True, text=True, check=True).stdout
    assert json.loads(output) == []
