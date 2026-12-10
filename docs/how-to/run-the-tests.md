# Run the tests

```bash
uv run --extra test pytest -q
```

The tests run on a local `http.server` site (`tests/conftest.py`); nothing touches the network. The browser tests
need, once:

```bash
uv run --extra test playwright install chromium
uv run source-capture install-singlefile        # the `single` level: pinned single-file-cli, via pnpm
```

`tests/test_api.py` is the [release gate](../explanation/release-gate.md): one test per promise in the API.
`tests/test_stdlib_only.py` keeps the core (Source, the selectors, the resolver, the store, the fetcher) importable
with no dependency installed. `tests/test_readme.py` runs the README's quick start.

The docs: `uv run --extra test --group docs mkdocs serve` (the gallery runs the examples, one of which drives headless
Chromium). Python 3.13 (`.python-version`): mkdocs-gallery 0.10.4 breaks on 3.14.
