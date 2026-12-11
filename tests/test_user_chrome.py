"""The user_chrome rung (source_capture.user_chrome): the last resort after a bot wall, reading the page in Zach's own
Chrome through a Claude in Chrome sub-agent. Every test injects a fake sub-process (no live Chrome); the one live smoke
test runs only with SOURCE_CAPTURE_LIVE_CHROME=1 (it opens a tab in the real browser)."""

from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess

import pytest

from source_capture import Blocked, Fetched, NotFound, fetch_ladder
from source_capture.cache import Cache
from source_capture.ladder import LADDER
from source_capture.user_chrome import MODEL, UserChrome, build_prompt, looks_like_file, ready_account

from test_ladder import AD60, CLOUDFLARE, ReplayFetcher, fixture, no_api

STATUS = """personal        zach.yamaoka@gmail.com       Profile 1  ready
bam             zach@bamrobotics.com         Default    ready
dfuture         zach@dfuture.dental          Profile 3  extension not installed
personal2       zachyamaoka2@gmail.com       -          no Chrome profile signed in as this email
"""
NONE_READY = """personal        zach.yamaoka@gmail.com       Profile 1  ready, profile not loaded
dfuture         zach@dfuture.dental          Profile 3  extension not installed
"""
PAGE_TEXT = "AD Series 60mm 10:1 Helical Planetary Gearbox AD60-G10-D14. Backlash 3 arcmin. " * 20
PDF = "https://files.omc-stepperonline.com/datasheet/AD60-G10-D14.pdf"


def out_dir_of(argv: list[str]) -> pathlib.Path:
    return pathlib.Path(re.search(r"(\S+)/result\.json", argv[-1]).group(1))


class FakeClaude:
    """Stands in for `claude -p --chrome`: writes what the sub-agent would and records how it was called."""

    def __init__(self, result: dict, text: str = "", downloads: pathlib.Path | None = None, file_bytes=b""):
        self.result, self.text, self.downloads, self.file_bytes = result, text, downloads, file_bytes
        self.calls: list[tuple[list[str], dict]] = []

    def __call__(self, argv, env, timeout):
        self.calls.append((argv, env))
        out = out_dir_of(argv)
        if self.text:
            (out / "page.txt").write_text(self.text)
        result = json.loads(json.dumps(self.result))
        if self.downloads is not None:
            for name in re.findall(r'a\.download = "([^"]+)"', argv[-1]):
                (self.downloads / name).write_bytes(self.file_bytes)
        (out / "result.json").write_text(json.dumps(result))
        return subprocess.CompletedProcess(argv, 0, "ok", "")


def walled_fetcher(tmp_path, target=AD60):
    return ReplayFetcher(Cache(tmp_path), {target: (403, CLOUDFLARE, fixture("omc-stepperonline-ad60-403.html")),
                                           "https://archive.org/wayback/available*": (
                                               200, {"Content-Type": "application/json"},
                                               b'{"archived_snapshots": {}}')})


def ladder(target, fetcher, chrome):
    return fetch_ladder(target, fetcher=fetcher, github_api=no_api, search_code=None, makers={}, user_chrome=chrome)


OK = {"status": "ok", "saw": "the product page", "title": "AD Series 60mm ... AD60-G10-D14", "final_url": AD60,
      "links": [{"text": "Datasheet", "url": PDF}], "files": []}


# --- ordering -----------------------------------------------------------------------------------------------
def test_user_chrome_is_the_last_rung():
    assert [rung.name for rung in LADDER][-1] == "user_chrome"


def test_it_runs_only_after_a_bot_wall_left_everything_blocked(tmp_path):
    fake = FakeClaude(OK, PAGE_TEXT)
    chrome = UserChrome(runner=fake, status=lambda: STATUS)
    # a reachable page: the plain rung fetches it; Chrome is never asked
    page = "https://example.org/page"
    fetcher = ReplayFetcher(Cache(tmp_path), {page: (200, {"Content-Type": "text/html"},
                                                     b"<html><title>x</title><p>" + b"real words " * 50 + b"</p>")})
    assert ladder(page, fetcher, chrome).via == "plain" and not fake.calls
    # a missing page (404, not a wall): NotFound, Chrome never asked
    assert isinstance(ladder("https://example.org/gone", fetcher, chrome), NotFound) and not fake.calls
    # a refused host is never read in the user's browser either
    assert not isinstance(ladder("https://www.mcmaster.com/91251A540/", fetcher, chrome), Fetched) and not fake.calls
    # the AD60 wall: plain blocked, alternates found nothing, then Chrome
    outcome = ladder(AD60, walled_fetcher(tmp_path), chrome)
    assert isinstance(outcome, Fetched) and outcome.via == "user_chrome" and len(fake.calls) == 1
    rungs = [a.rung for a in outcome.tried if a.result != "skipped"]
    assert rungs.index("plain") < rungs.index("alternates") < rungs.index("user_chrome")


def test_success_is_fetched_with_the_page_text_and_links(tmp_path):
    fake = FakeClaude(OK, PAGE_TEXT)
    outcome = ladder(AD60, walled_fetcher(tmp_path), UserChrome(runner=fake, status=lambda: STATUS))
    assert isinstance(outcome, Fetched)
    page, links = outcome.files
    assert page.media_type == "text/plain" and "AD60-G10-D14" in page.path.read_text()
    assert json.loads(links.path.read_text())[0]["url"] == PDF
    argv, env = fake.calls[0]
    assert env["CLAUDE_CONFIG_DIR"].endswith(".claude-personal") and "CLAUDECODE" not in env
    assert argv[argv.index("--model") + 1] == MODEL and "haiku" not in " ".join(argv).lower()
    assert "--chrome" in argv and "mcp__claude-in-chrome__computer" in argv   # click tool disallowed
    # the page text never stands in for the page in the plain fetcher's cache
    assert Cache(tmp_path).latest_retrieval(AD60) is None


# --- walls, accounts, sign-in ---------------------------------------------------------------------------------
@pytest.mark.parametrize("result,text", [
    ({"status": "wall", "saw": "Cloudflare 'Verify you are human' checkbox"}, ""),
    ({"status": "ok", "title": "Just a moment...", "final_url": AD60}, "Checking your browser before accessing."),
    ({"status": "ok", "title": "", "final_url": AD60}, "Access denied. You do not have access to this page."),
])
def test_a_challenge_seen_in_chrome_is_blocked_and_never_touched(tmp_path, result, text):
    outcome = ladder(AD60, walled_fetcher(tmp_path), UserChrome(runner=FakeClaude(result, text), status=lambda: STATUS))
    assert isinstance(outcome, Blocked) and outcome.reason.startswith("bot wall")
    assert "user's Chrome" in outcome.reason


def test_the_prompt_forbids_touching_a_challenge_and_opens_a_new_tab(tmp_path):
    prompt = build_prompt(AD60, [(PDF, "source-capture-x-1-a.pdf")], tmp_path)
    for must in ("do NOT click", "CAPTCHA", "verify you are human", "Access denied", "Never sign in", "NEW tab",
                 "tabs_close_mcp", "select:mcp__claude-in-chrome__tabs_context_mcp"):
        assert must in prompt, must


def test_no_ready_account_is_blocked(tmp_path):
    fake = FakeClaude(OK, PAGE_TEXT)
    outcome = ladder(AD60, walled_fetcher(tmp_path), UserChrome(runner=fake, status=lambda: NONE_READY))
    assert isinstance(outcome, Blocked) and outcome.reason == "no Chrome with Claude extension ready"
    assert not fake.calls


def test_account_choice_prefers_personal_then_the_first_ready():
    assert ready_account(STATUS) == "personal"
    assert ready_account(STATUS.replace("Profile 1  ready", "Profile 1  extension not installed")) == "bam"
    assert ready_account(NONE_READY) is None and ready_account("") is None


def test_a_login_locked_file_is_blocked_needs_sign_in(tmp_path):
    result = {"status": "ok", "files": [{"url": PDF, "status": "needs_sign_in", "saw": "Log in to download",
                                         "answer": {"ok": False, "status": 200, "type": "text/html",
                                                    "text": "Log in to download this file"}}]}
    fake = FakeClaude(result)
    outcome = ladder(PDF, walled_fetcher(tmp_path, PDF), UserChrome(runner=fake, status=lambda: STATUS,
                                                                    downloads=lambda: tmp_path))
    assert isinstance(outcome, Blocked) and outcome.reason == "needs sign-in"
    assert looks_like_file(PDF) and "a.download" in fake.calls[0][0][-1]


def test_a_file_saved_through_chrome_is_stored_and_its_download_removed(tmp_path, monkeypatch):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    pdf_bytes = b"%PDF-1.4\n% AD60-G10-D14 datasheet\n%%EOF\n"
    fake = FakeClaude({"status": "ok", "files": [{"url": PDF, "status": "saved",
                                                  "answer": {"ok": True, "type": "application/pdf",
                                                             "bytes": len(pdf_bytes), "url": PDF}}]},
                      downloads=downloads, file_bytes=pdf_bytes)
    outcome = UserChrome(runner=fake, status=lambda: STATUS, downloads=lambda: downloads).fetch(
        None, files=(PDF,), cache=Cache(tmp_path / "store"))
    assert isinstance(outcome, Fetched) and outcome.file.media_type == "application/pdf"
    assert outcome.file.path.read_bytes() == pdf_bytes and not list(downloads.iterdir())


def test_a_saved_file_wins_over_a_wall_seen_afterwards(tmp_path):
    # measured live 2026-12-10: the page's fetch saved the AD60 PDF, then the sub-agent opened the file URL anyway
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    fake = FakeClaude({"status": "ok", "files": [{"url": PDF, "status": "wall", "saw": "Just a moment...",
                                                  "answer": {"ok": True, "type": "application/pdf", "url": PDF}}]},
                      downloads=downloads, file_bytes=b"%PDF-1.7\n%%EOF\n")
    outcome = UserChrome(runner=fake, status=lambda: STATUS, downloads=lambda: downloads).fetch(
        None, files=(PDF,), cache=Cache(tmp_path / "store"))
    assert isinstance(outcome, Fetched) and outcome.file.media_type == "application/pdf"


def test_never_haiku(tmp_path):
    with pytest.raises(ValueError):
        UserChrome(runner=FakeClaude(OK), status=lambda: STATUS, model="claude-haiku-4-5").fetch(
            AD60, cache=Cache(tmp_path))


def test_the_rung_is_off_by_env_in_tests(tmp_path):
    outcome = fetch_ladder(AD60, fetcher=walled_fetcher(tmp_path), github_api=no_api, search_code=None, makers={})
    assert any(a.rung == "user_chrome" and a.result == "skipped" and "off" in a.reason for a in outcome.tried)


# --- live (opens a tab in the real Chrome) ---------------------------------------------------------------------
@pytest.mark.network
@pytest.mark.skipif(os.environ.get("SOURCE_CAPTURE_LIVE_CHROME") != "1",
                    reason="opens a tab in the user's real Chrome: set SOURCE_CAPTURE_LIVE_CHROME=1")
def test_live_ad60_through_the_users_chrome(tmp_path):
    outcome = UserChrome(log=print).fetch(AD60, cache=Cache(tmp_path))
    print(outcome)
    if isinstance(outcome, Fetched):
        assert "AD60" in outcome.file.path.read_text().upper()
    else:
        assert isinstance(outcome, Blocked)
