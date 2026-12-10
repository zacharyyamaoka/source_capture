Response bodies recorded 2026-12-10 for tests/test_ladder.py (the fetch ladder's regression cases):

- `omc-stepperonline-ad60-403.html`: www.omc-stepperonline.com's Cloudflare "Access denied" page (HTTP 403, `server:
  cloudflare`) for the AD60-G10-D14 product page; its 1.3 MB inline JPEG is replaced by a few base64 bytes.
- `stepperonline-ca-challenge.html`: www.stepperonline.ca's 1661-byte JS cookie challenge (sets a cookie, reloads).
- `stepperonline-ca-ad60-trimmed.html`: the real AD60-G10-D14 page served by stepperonline.ca the same day, trimmed by
  hand to its head, a short body and Cloudflare's injected `challenge-platform/scripts/jsd` script (not a wall).
- `fdcanusb-enclosure-contents.json`: GitHub contents API listing of mjbots/fdcanusb hw/enclosure/fdcanusb_20200122 at
  eb2c369; `fdcanusb-commit.json`: the commit's full sha; `tcan334-head.pdf`: the first 2 KB of hw/ref/tcan334.pdf.
