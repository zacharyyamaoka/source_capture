"""The core of source_capture — `Source`, the selectors, the resolver, the cache and the polite fetcher — is what
every source app imports (datasheet-extractor and robotparts only read and write selectors), so importing and using it
must pull in nothing but the stdlib. The browser levels are the `capture` extra and load only when a level needs them.

WHY measured, not trusted (moved from source_msgs, 2026-12-10): a stray `import PIL` would make datasheet-extractor
install Pillow or Playwright just to parse a `where` — the coupling the stdlib-only core exists to avoid.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"


def test_import_and_use_loads_only_the_stdlib():
    program = f"""
import json, sys
sys.path.insert(0, {str(SRC)!r})
before = set(sys.modules)
import source_capture
from source_capture import CaptureConfig, PageBox, Source, parse
link = Source.from_url("https://example.com/a.pdf")
assert parse(PageBox(1, 0.01, 0.01, 0.05, 0.05).compact()) == PageBox(1, 0.01, 0.01, 0.05, 0.05)
Source.from_dict(link.to_dict()); CaptureConfig(keep=("html",))
loaded = {{name.split(".")[0] for name in set(sys.modules) - before}}
print(json.dumps(sorted(loaded - set(sys.stdlib_module_names) - {{"source_capture"}})))
"""
    # -I: isolated mode, so neither the cwd nor site-packages can lend it a module.
    output = subprocess.run([sys.executable, "-I", "-c", program], capture_output=True, text=True, check=True).stdout
    assert json.loads(output) == []
