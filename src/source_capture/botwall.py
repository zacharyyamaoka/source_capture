"""Is this response a bot wall instead of the page asked for? A pure function of status, headers and body.

A bot wall is a Cloudflare "Access denied" or challenge page, a CAPTCHA, a JS cookie challenge ("set a cookie, reload")
or another vendor's interstitial (Incapsula, PerimeterX, DataDome, Akamai, Alibaba's "punish" slider). The fetch
ladder (`source_capture.ladder`) classifies it as `Blocked(reason="bot wall: …")` and moves on to alternate sources.

WHY never retried around (Zach, 2026-12-10, robotparts docs/sellers.md "a bot wall is never worked around"): solving a
challenge, running its script in a headless browser, a proxy or a borrowed User-Agent are all ways of pretending to be
someone else. Find the fact elsewhere instead.

WHY Cloudflare's `/cdn-cgi/challenge-platform/scripts/jsd/main.js` alone is not a signal: Cloudflare injects that
script into ordinary pages too (stepperonline.ca's real AD60-G10-D14 product page carries it, 2026-12-10). It counts
only on a page with nothing else to read.
"""

from __future__ import annotations

import re

# Words in a page's <title> that only a wall uses as its title.
WALL_TITLE = re.compile(r"(?i)just a moment\.\.\.|attention required|access denied|security check|are you a robot|"
                        r"verify you are (a )?human|ddos-guard|pardon our interruption|request unsuccessful|"
                        r"captcha|human verification|access to this page has been denied|you have been blocked")
# Markers only a challenge or wall page carries, whatever its size.
WALL_MARKERS = re.compile(r"(?i)_cf_chl_opt|<punish-component|/AWSC/CAPTCHA/|sufei-punish|_Incapsula_Resource|"
                          r"captcha-delivery\.com")
# Markers a wall carries but a real page can too (a Turnstile or reCAPTCHA widget on a sign-up form: cubemars.com's
# AK80-9 page has `cf-chl-widget-…` in its register dialog), so they count only on a page with little else on it.
WEAK_WALL_MARKERS = re.compile(r"(?i)cf-chl-|cf_chl_|challenges\.cloudflare\.com|turnstile|px-captcha|perimeterx|"
                               r"g-recaptcha|h-captcha|hcaptcha")
# Phrases a short page uses to say "you are blocked" (an <h1>, a paragraph), counted only when the page is short.
WALL_PHRASES = re.compile(r"(?i)access denied|you do not have access to|request to access|has been blocked|"
                          r"please enable (javascript and )?cookies|checking your browser|verify you are human|"
                          r"are you a robot|unusual traffic|captcha|reference #\s*[0-9a-f.]+")
DATA_URI = re.compile(rb"data:[a-z/+.-]+;base64,[A-Za-z0-9+/=]+")
SCRIPT_OR_STYLE = re.compile(r"(?is)<(script|style|noscript)\b.*?</\1>")
TAG = re.compile(r"(?s)<[^>]+>")
SHORT_TEXT = 600          # visible characters; a wall says little
SHORT_PAGE = 20_000       # bytes of markup once inline images are dropped


def visible_text(html: str) -> str:
    """The words a reader would see: scripts, styles and tags dropped, whitespace collapsed."""
    return " ".join(TAG.sub(" ", SCRIPT_OR_STYLE.sub(" ", html)).split())


def _header(headers, name: str) -> str:
    for key, value in (headers.items() if hasattr(headers, "items") else headers or ()):
        if key.lower() == name:
            return str(value)
    return ""


def bot_wall_reason(status: int | None, headers, body: bytes) -> str | None:
    """Why this response is a bot wall (one line, for `Blocked.reason`), or None when it is not one."""
    if _header(headers, "cf-mitigated").lower() == "challenge":
        return "Cloudflare challenge (cf-mitigated: challenge)"
    server = _header(headers, "server").lower()
    markup = DATA_URI.sub(b"data:", body[:4 * 1024 * 1024]).decode("utf-8", errors="replace")
    if not markup.strip():
        return None
    title_match = re.search(r"(?is)<title[^>]*>(.*?)</title>", markup)
    title = " ".join(title_match.group(1).split()) if title_match else ""
    if WALL_TITLE.search(title):
        return f"wall page titled '{title[:80]}'" + (f" (HTTP {status}, {server})" if server else "")
    marker = WALL_MARKERS.search(markup)
    if marker:
        return f"challenge page ({marker.group(0)})"
    text = visible_text(markup)
    short = len(text) < SHORT_TEXT and len(markup) < SHORT_PAGE
    weak = WEAK_WALL_MARKERS.search(markup)
    if short and weak:
        return f"challenge page ({weak.group(0)})"
    phrase = WALL_PHRASES.search(text)
    if short and phrase:
        who = "Cloudflare" if "cloudflare" in server or "__CF$cv$params" in markup else (server or "the site")
        return f"{who} '{phrase.group(0)}' page (HTTP {status})"
    if short and not title and not text and re.search(r"location\.reload", markup) and re.search(
            r"document\.cookie|cookieStore", markup):
        return "JS cookie challenge (sets a cookie, then reloads; never run)"
    if short and not text and status in (403, 429, 503) and ("cloudflare" in server or "challenge-platform" in markup):
        return f"Cloudflare HTTP {status} with an empty page"
    return None
