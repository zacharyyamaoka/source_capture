"""The fetch ladder (source_capture.ladder) and bot-wall classification (source_capture.botwall), on the three cases
that once ended as a "please download this" chore for Zach (2026-12-10, /rate bad):

1. mjbots/fdcanusb at eb2c369: hw/ref/tcan334.pdf and the hw/enclosure/fdcanusb_20200122 directory -> fetched by the
   github rung (raw.githubusercontent.com + the contents API, pinned to the full commit sha);
2. the AD60-G10-D14 page on www.omc-stepperonline.com -> a Cloudflare "Access denied" 403 is Blocked (bot wall), never
   a FetchError, and the ladder goes on to the alternates;
3. a stepperonline.ca JS cookie challenge body -> classified as a bot wall.

Offline tests replay recorded bodies (tests/fixtures/ladder/README.md) through the real Fetcher; the `network` tests
ask the live sites (skip them with `-m "not network"`; they skip themselves when GitHub is unreachable).
"""

from __future__ import annotations

import json
import pathlib
import socket

import pytest

from source_capture import Blocked, Fetched, NotFound, fetch_ladder
from source_capture.botwall import bot_wall_reason
from source_capture.cache import Cache
from source_capture.fetch import ANY_MEDIA_TYPE, BotWall, FetchError, Fetcher
from source_capture.ladder import parse_repo_ref, sibling_urls

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "ladder"
SHA = "eb2c3697f1ebfebf2bb77201de753830bfd7f941"
AD60 = ("https://www.omc-stepperonline.com/ad-series-60mm-10-1-helical-planetary-gearbox-backlash-3arcmin-for-servo-"
        "motors-ip65-ad60-g10-d14")
CLOUDFLARE = {"Content-Type": "text/html; charset=UTF-8", "Server": "cloudflare"}
MANUAL_CHORE = ("save from a browser", "download manually", "download it manually", "manually download", "by hand",
                "needs you", "ask zach", "ask the user")


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


class ReplayFetcher(Fetcher):
    """The real Fetcher (robots, walls, media types, the store), answering from a dict instead of the network."""

    def __init__(self, cache: Cache, answers: dict[str, tuple[int, dict, bytes]], **kwargs):
        super().__init__(cache, media_types=ANY_MEDIA_TYPE, robots="local", sleep=lambda seconds: None, **kwargs)
        self.answers = answers
        self.asked: list[str] = []

    def _request(self, url, max_bytes, robots=False):
        self.asked.append(url)
        if robots:
            return 404, {}, b""
        for prefix, answer in self.answers.items():
            if url == prefix or (prefix.endswith("*") and url.startswith(prefix[:-1])):
                return answer
        return 404, {"Content-Type": "text/plain"}, b"404: Not Found"


def no_api(path):
    raise OSError("no gh in this test")


# --- bot walls ----------------------------------------------------------------------------------------
def test_the_ad60_cloudflare_access_denied_page_is_a_bot_wall():
    reason = bot_wall_reason(403, CLOUDFLARE, fixture("omc-stepperonline-ad60-403.html"))
    assert reason and "Access denied" in reason and "Cloudflare" in reason


def test_a_stepperonline_ca_cookie_challenge_is_a_bot_wall():
    reason = bot_wall_reason(200, CLOUDFLARE, fixture("stepperonline-ca-challenge.html"))
    assert reason and "challenge" in reason


def test_a_real_page_carrying_cloudflares_injected_script_is_not_a_wall():
    page = fixture("stepperonline-ca-ad60-trimmed.html")
    assert b"challenge-platform" in page
    assert bot_wall_reason(200, CLOUDFLARE, page) is None


def test_a_real_page_with_a_turnstile_widget_is_not_a_wall():
    page = (FIXTURES.parent / "cubemars-ak80-9.html").read_bytes()
    assert b"cf-chl-widget" in page and bot_wall_reason(200, CLOUDFLARE, page) is None


def test_other_walls_and_plain_pages():
    assert bot_wall_reason(403, {"cf-mitigated": "challenge"}, b"<html></html>")
    assert bot_wall_reason(503, CLOUDFLARE, b"<html><head><title>Just a moment...</title></head></html>")
    assert bot_wall_reason(200, {}, b"<html><script src='https://geo.captcha-delivery.com/c.js'></script></html>")
    assert bot_wall_reason(404, {}, b"404: Not Found") is None
    assert bot_wall_reason(200, {}, b"<html><title>AK80-9</title><p>Rated torque 9 Nm</p></html>") is None


def test_the_fetcher_raises_botwall_and_never_stores_the_wall(tmp_path):
    cache = Cache(tmp_path)
    fetcher = ReplayFetcher(cache, {AD60: (403, CLOUDFLARE, fixture("omc-stepperonline-ad60-403.html"))})
    with pytest.raises(BotWall, match="bot wall"):
        fetcher.fetch(AD60)
    assert cache.latest_retrieval(AD60) is None
    challenge = ReplayFetcher(cache, {"https://www.stepperonline.ca/x": (200, CLOUDFLARE,
                                                                         fixture("stepperonline-ca-challenge.html"))})
    with pytest.raises(BotWall):
        challenge.fetch("https://www.stepperonline.ca/x")
    assert cache.latest_retrieval("https://www.stepperonline.ca/x") is None


def test_robots_local_is_advisory_and_obey_still_refuses(site, tmp_path):
    from source_capture.fetch import FetchRefused

    with pytest.raises(FetchRefused):
        Fetcher(Cache(tmp_path)).fetch(f"{site}/private/page")
    logged = []
    allowed, why = Fetcher(Cache(tmp_path), robots="local", log=logged.append).allowed(f"{site}/private/page")
    assert allowed and "advisory" in why and logged
    with pytest.raises(ValueError):
        Fetcher(Cache(tmp_path), robots="ignore")


# --- the github rung ------------------------------------------------------------------------------------
def test_repo_references_parse():
    assert parse_repo_ref("https://github.com/mjbots/fdcanusb/blob/eb2c369/hw/ref/tcan334.pdf").kind == "file"
    tree = parse_repo_ref("https://github.com/mjbots/fdcanusb/tree/eb2c369/hw/enclosure/fdcanusb_20200122")
    assert (tree.owner, tree.repo, tree.ref, tree.path, tree.kind) == (
        "mjbots", "fdcanusb", "eb2c369", "hw/enclosure/fdcanusb_20200122", "dir")
    bare = parse_repo_ref("mjbots/fdcanusb @ eb2c369 hw/ref/tcan334.pdf")
    assert (bare.owner, bare.repo, bare.ref, bare.path) == ("mjbots", "fdcanusb", "eb2c369", "hw/ref/tcan334.pdf")
    assert parse_repo_ref("mjbots/fdcanusb@eb2c369:hw/enclosure/").kind == "dir"
    assert parse_repo_ref("https://gist.github.com/someone/0123456789abcdef").host == "gist"
    assert parse_repo_ref("https://gitlab.com/group/proj/-/blob/main/a/b.pdf").host == "gitlab"
    assert parse_repo_ref(AD60) is None


def github_answers():
    raw = f"https://raw.githubusercontent.com/mjbots/fdcanusb/{SHA}/"
    octet = {"Content-Type": "application/octet-stream"}
    return {
        raw + "hw/ref/tcan334.pdf": (200, octet, fixture("tcan334-head.pdf")),
        raw + "hw/enclosure/fdcanusb_20200122/fdcanusb_enclosure.3mf": (200, octet, b"PK\x03\x04 3mf"),
        raw + "hw/enclosure/fdcanusb_20200122/fdcanusb_enclosure_bottom.stl": (200, octet, b"\x00" * 84 + b"bottom"),
        raw + "hw/enclosure/fdcanusb_20200122/fdcanusb_enclosure_top.stl": (200, octet, b"\x00" * 84 + b"top"),
    }


def github_api(path):
    if path == "/repos/mjbots/fdcanusb/commits/eb2c369":
        return json.loads(fixture("fdcanusb-commit.json"))
    if path == f"/repos/mjbots/fdcanusb/contents/hw/enclosure/fdcanusb_20200122?ref={SHA}":
        return json.loads(fixture("fdcanusb-enclosure-contents.json"))
    raise ValueError(f"unexpected API path {path}")


@pytest.mark.parametrize("target", ["mjbots/fdcanusb@eb2c369:hw/ref/tcan334.pdf",
                                    "https://github.com/mjbots/fdcanusb/blob/eb2c369/hw/ref/tcan334.pdf"])
def test_tcan334_is_fetched_by_the_github_rung_pinned_to_the_commit(tmp_path, target):
    fetcher = ReplayFetcher(Cache(tmp_path), github_answers())
    outcome = fetch_ladder(target, fetcher=fetcher, github_api=github_api, search_code=None, makers={})
    assert isinstance(outcome, Fetched) and outcome.via == "github"
    assert outcome.file.media_type == "application/pdf" and SHA in outcome.file.url
    assert not any("github.com/mjbots/fdcanusb/blob" in url for url in fetcher.asked)   # never the web page


def test_the_enclosure_directory_is_fetched_file_by_file(tmp_path):
    fetcher = ReplayFetcher(Cache(tmp_path), github_answers())
    outcome = fetch_ladder("https://github.com/mjbots/fdcanusb/tree/eb2c369/hw/enclosure/fdcanusb_20200122",
                           fetcher=fetcher, github_api=github_api, search_code=None, makers={})
    assert isinstance(outcome, Fetched)
    assert [file.name.rsplit("/", 1)[-1] for file in outcome.files] == [
        "fdcanusb_enclosure.3mf", "fdcanusb_enclosure_bottom.stl", "fdcanusb_enclosure_top.stl"]
    assert all(file.path.is_file() for file in outcome.files)


# --- the plain rung, walls and alternates -----------------------------------------------------------------
def test_ad60_com_is_blocked_by_a_bot_wall_not_a_fetch_error(tmp_path):
    fetcher = ReplayFetcher(Cache(tmp_path), {AD60: (403, CLOUDFLARE, fixture("omc-stepperonline-ad60-403.html")),
                                              "https://archive.org/wayback/available*": (
                                                  200, {"Content-Type": "application/json"},
                                                  b'{"url": "x", "archived_snapshots": {}}')})
    outcome = fetch_ladder(AD60, model="AD60-G10-D14", fetcher=fetcher, github_api=no_api, search_code=None, makers={})
    assert isinstance(outcome, Blocked) and outcome.reason.startswith("bot wall")
    rungs = {(a.rung, a.result) for a in outcome.tried}
    assert ("plain", "blocked") in rungs and ("browser", "skipped") in rungs
    assert any(a.rung == "alternates" and "stepperonline.ca" in a.url for a in outcome.tried)


def test_ad60_is_fetched_from_the_sibling_store_when_it_names_the_model(tmp_path):
    sibling = AD60.replace("omc-stepperonline.com", "stepperonline.ca")
    fetcher = ReplayFetcher(Cache(tmp_path), {
        AD60: (403, CLOUDFLARE, fixture("omc-stepperonline-ad60-403.html")),
        sibling: (301, {"Location": sibling + ".html"}, b""),
        sibling + ".html": (200, CLOUDFLARE, fixture("stepperonline-ca-ad60-trimmed.html"))})
    outcome = fetch_ladder(AD60, model="AD60-G10-D14", fetcher=fetcher, github_api=no_api, search_code=None, makers={})
    assert isinstance(outcome, Fetched) and outcome.via == "alternates"
    assert outcome.file.final_url == sibling + ".html" and "names AD60-G10-D14" in outcome.note
    wrong = fetch_ladder(AD60, model="AD60-G20-D14", fetcher=fetcher, github_api=no_api, search_code=None, makers={})
    assert not isinstance(wrong, Fetched)   # an alternate that names another model is never taken


def test_sibling_domains_come_from_makers_toml_and_the_builtin_table():
    makers = {"acme": {"domains": ["acme.com", "acme.de", "acme.github.io"]}}
    assert sibling_urls("https://www.acme.com/p/x.pdf", makers) == ["https://www.acme.de/p/x.pdf"]
    assert sibling_urls(AD60, {})[0].startswith("https://www.stepperonline.ca/ad-series-60mm")


def test_a_missing_page_is_not_found_and_says_where_it_looked(tmp_path):
    fetcher = ReplayFetcher(Cache(tmp_path), {"https://archive.org/wayback/available*": (
        200, {"Content-Type": "application/json"}, b'{"archived_snapshots": {}}')})
    outcome = fetch_ladder("https://example.org/gone.pdf", fetcher=fetcher, github_api=no_api, search_code=None,
                           makers={})
    assert isinstance(outcome, NotFound)
    assert {a.rung for a in outcome.tried} == {"github", "plain", "browser", "alternates", "user_chrome"}


def test_no_outcome_ever_asks_a_person_to_download(tmp_path):
    from source_capture.ladder import describe

    fetcher = ReplayFetcher(Cache(tmp_path), {AD60: (403, CLOUDFLARE, fixture("omc-stepperonline-ad60-403.html"))})
    for target in (AD60, "https://example.org/gone.pdf"):
        text = "\n".join(describe(fetch_ladder(target, fetcher=fetcher, github_api=no_api, search_code=None,
                                               makers={}))).lower()
        assert not any(chore in text for chore in MANUAL_CHORE), text


def test_fetch_error_is_still_raised_for_a_plain_error(tmp_path):
    fetcher = ReplayFetcher(Cache(tmp_path), {"https://example.org/a": (500, {}, b"oops")})
    with pytest.raises(FetchError):
        fetcher.fetch("https://example.org/a")


# --- live (network) ---------------------------------------------------------------------------------------
def _online() -> bool:
    try:
        socket.create_connection(("raw.githubusercontent.com", 443), timeout=5).close()
        return True
    except OSError:
        return False


network = pytest.mark.skipif(not _online(), reason="offline")


@pytest.mark.network
@network
def test_live_fdcanusb_items_come_through_the_github_rung(tmp_path):
    pdf = fetch_ladder("mjbots/fdcanusb@eb2c369:hw/ref/tcan334.pdf", cache=Cache(tmp_path), search_code=None, makers={})
    assert isinstance(pdf, Fetched) and pdf.via == "github" and pdf.file.media_type == "application/pdf"
    tree = fetch_ladder("https://github.com/mjbots/fdcanusb/tree/eb2c369/hw/enclosure/fdcanusb_20200122",
                        cache=Cache(tmp_path), search_code=None, makers={})
    assert isinstance(tree, Fetched) and len(tree.files) == 3


@pytest.mark.network
@network
def test_live_ad60_is_fetched_naming_the_model_or_blocked_never_an_error(tmp_path):
    # WHY either: Cloudflare's deny on omc-stepperonline.com comes and goes (403 at 11:51, 200 at 11:58 on 2026-12-10).
    outcome = fetch_ladder(AD60, model="AD60-G10-D14", cache=Cache(tmp_path), search_code=None, makers={},
                           browser=False)
    if isinstance(outcome, Fetched):
        assert b"AD60-G10-D14" in outcome.file.path.read_bytes()
    else:
        assert isinstance(outcome, Blocked) and "bot wall" in outcome.reason
