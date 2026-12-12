# Install

```mermaid
flowchart LR
    core["pip install source-capture<br/>core: Source + selectors, stdlib only"] --> use["capture a file, parse a selector,<br/>fetch politely (no browser)"]
    core --> extra["pip install source-capture[capture]<br/>the browser levels"]
    extra --> browser["playwright install chromium<br/>headless only"]
    browser --> levels["snapshot · pdf · archive"]
    extra --> sf["source-capture install-singlefile<br/>pinned single-file-cli via pnpm"]
    sf --> single["the single level"]
```

The core needs nothing; the browser levels are an extra.

<!-- --8<-- [start:install] -->
```bash
pip install "source-capture @ git+https://github.com/zacharyyamaoka/source_capture@v0.4"              # core: Source + selectors, stdlib only
pip install "source-capture[capture] @ git+https://github.com/zacharyyamaoka/source_capture@v0.4"     # the browser levels
playwright install chromium            # the browser the levels use (headless only)
source-capture install-singlefile      # only for the `single` level (pinned single-file-cli, via pnpm)
```

From a checkout: `uv sync --extra test`; tests: `uv run --extra test pytest -q` (all offline, on a local
`http.server` site) — see [Run the tests](https://zacharyyamaoka.github.io/source_capture/how-to/run-the-tests/).
<!-- --8<-- [end:install] -->
