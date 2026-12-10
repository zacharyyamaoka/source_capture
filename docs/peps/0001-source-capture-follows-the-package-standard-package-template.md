---
type: decision
id: "0001"
title: "source_capture follows the package standard (package_template)"
package: source_capture
status: accepted
date: 2026-12-10
decided_by: Zach
supersedes:
superseded_by:
related: ["[[Package Decisions — Standard (2026-12-10)]]", "[[Standard Software Package Git Templates]]"]
tags: [decision]
---

# 0001 · source_capture follows the package standard (package_template)

## Context

Zach, 2026-12-10 (zach_brain "Standard Software Package Git Templates"): "all of my packages it would be nice if I get
a standard format for them … so all the software I am making kinda has the same shape."

Before this, source_capture was a README carrying everything (the levels, the lookup order, politeness, the check,
install, tests, depends-on / used-by by hand) and no docs site.

## Options

- Keep the hand-made layout: every repo in the family differed, and the hand-kept "Used by" list was already stale.
- A stock generator template unchanged (scientific-python/cookie): no Diátaxis folders, no gallery, no dependency graph.
- **package_template** (copier): Diátaxis docs on MkDocs Material, a light README map, generated Built on / Used by,
  and these decision records.

## Decision

Migrated onto github.com/zacharyyamaoka/package_template's shape by hand, following source-highlighter's migration
(36d8940): one language, so `src/ tests/ examples/` stay at the root; the README keeps the standard headings and the
docs home includes its sections; the README's long sections moved to `docs/how-to/` and `docs/explanation/`
(`contract.md` is new, written from what the README promised); `package.toml` declares Built on; `examples/plot_NN_*.py`
feed the gallery, run offline against a local `http.server` site and `tests/fixtures/`. No module moved or renamed:
consumers import `source_capture` as before.

## Consequences

Every package reads the same way and restyles together. Changes to the shape go into the template, never one repo.
The docs build needs Python 3.13 (`.python-version`): mkdocs-gallery 0.10.4 breaks on 3.14. The gallery's snapshot
example runs headless Chromium, so the docs workflow installs it.
