# Release gate

`tests/test_api.py` is [the API](../reference/index.md#at-a-glance) as one test per promise (public imports and the installed `source-capture`
command only, on the local `http.server` site; no network). Green → tag.

```mermaid
flowchart LR
    api["the API: one promise each<br/>Source · selectors · capture · check · CLI"] --> t["tests/test_api.py<br/>public imports + the installed command"]
    t --> site["a local http.server site<br/>no network"]
    t --> gate{"all green?"}
    gate -->|yes| tag(["tag the release"])
    gate -->|no| fix(["fix first, no tag"])
```

| promise | test (`tests/test_api.py::…`) |
|---|---|
| `from_url` is a link, no request | `test_from_url_is_link_only_no_network` |
| `from_file` / `from_text` / `from_bundle` save and read bytes | `test_from_file_is_saved_as_itself_with_its_kind_sniffed_from_the_bytes`, `test_from_text_is_content_addressed`, `test_from_bundle_reads_a_folder_capture_wrote` |
| identity, JSON, frozen | `test_id_is_the_bytes_sha256_or_for_a_link_the_origins`, `test_to_dict_and_from_dict_round_trip_as_a_contract_reference`, `test_source_is_frozen_and_validates_its_fields` |
| `.capture()` chains, `.highlight()` hands off lazily | `test_capture_method_returns_the_saved_source_so_it_chains`, `test_highlight_is_a_thin_lazy_hand_off_to_source_highlighter`, `test_highlight_without_source_highlighter_names_the_install` |
| selectors round-trip, convert, refuse | `test_every_selector_round_trips_through_its_compact_string` (×8), `test_parse_reads_the_readme_page_box`, `test_to_location_converts_per_kind_and_says_why_it_cannot`, `test_from_location_and_as_selector_read_back_what_to_location_wrote`, `test_selectors_refuse_impossible_addresses` |
| `CaptureConfig` levels | `test_capture_config_always_keeps_link_and_refuses_unknown_levels` |
| `capture()` local first, refresh/offline, `out`, PDFs | `test_capture_is_local_first_a_stored_copy_makes_no_request`, `test_capture_reads_a_saved_source_and_a_local_file_in_place`, `test_capture_refresh_asks_live_and_offline_never_does`, `test_capture_out_receives_the_kept_levels_and_is_searched_first`, `test_a_pdf_or_image_has_one_level_its_own_bytes` |
| `Unavailable` / `BrowserUnavailable` / polite | `test_unavailable_lists_every_place_tried_and_whether_live_was_refused`, `test_refused_hosts_are_never_fetched`, `test_browser_levels_without_the_capture_extra_raise_browser_unavailable` |
| browser levels + `size_table` | `test_browser_levels_are_kept_and_size_table_prices_every_level` |
| `check` / `fallback` | `test_check_says_live_deviated_or_link_only`, `test_check_is_dead_only_after_three_failures_a_day_apart`, `test_fallback_is_the_best_stored_copy` |
| CLI | `test_cli_saves_a_url_into_out_and_prints_what_it_holds`, `test_cli_offline_with_nothing_stored_fails_and_says_where_it_looked`, `test_cli_check_prints_the_status_as_json`, `test_cli_dry_sizes_measures_every_level_and_keeps_nothing` |
| core is stdlib only | `test_core_declares_no_dependencies_and_imports_only_the_stdlib` |

`tests/test_api.py`: 40 tests; full suite: 139 passed (v0.4, 2026-12-10); 140 with `tests/test_readme.py` (the package standard). `install-singlefile` is not gated (it
installs from the npm registry). Rerun:

```bash
uv run --directory /home/bam/source_capture --extra test pytest -q
```
