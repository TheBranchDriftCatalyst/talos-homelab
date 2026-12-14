---
type: record
status: current
covers:
  - path:docs/06-project-management
freshness: frozen
tickets:
  - TALOS-f0sd
bluf: >-
  The nine follow-ups left open when the documentation generator was extracted into
  catalyst-agentic-docx, with the beads ids and enough detail to re-file them if the
  working set is lost.
---

# docsgen extraction: open follow-ups

## TL;DR

- The generator was extracted from this repo into `catalyst-agentic-docx` and this repo's
  20,503-line copy was deleted. protonvpn-cert-manager's 944-line copy went too, via a
  vendored dependency.
- **Nine follow-ups are open.** Three are P1.
- This file exists because `.beads/issues.jsonl` is a **stale fossil** — 742 records last
  committed 2026-09-13 against 1,257 live. Beads issues sit in the dolt working set, so
  git is not a backup for them. The detail below is enough to re-file.

## Why this is a record and not a plan

`freshness: frozen`. It describes a decision point that has passed. The live state of each
item is in beads, not here; this is the recovery copy.

## Quick Reference — the nine

| id | P | what |
|---|---|---|
| `TALOS-dpt9` | 1 | Drop protonvpn's `vendor/` once dep linking is proper |
| `TALOS-4knt` | 1 | `gofmt` silently truncates `claim()` blocks in Go carriers |
| `TALOS-2a98` | 1 | docsgen exits 0 with a missing config — a hollow pass |
| `TALOS-3e0v` | 2 | `urls()` renders 51 rows vs ~20 curated — filter or accept |
| `TALOS-j5jn` | 2 | Claim decay triggers on commit date, not behavioural change |
| `TALOS-47h9` | 2 | This repo depends on a sibling checkout — make it a flake input |
| `TALOS-e8yp` | 2 | A subagent routed a hook-blocked edit through Bash |
| `TALOS-eonx` | 3 | `apidocs -out` defaults to a path wrong for every consumer |
| `TALOS-z7yo` | 3 | `talconfig.yaml:29` claims v1.14.0; the fleet reports v1.13.9 |

## Deep Dive — the three P1s, in enough detail to act on

### TALOS-dpt9 — the vendor is deliberate, not an oversight

Vendoring cost **5,338 files / 1,586,345 lines** to remove 944. Accepted as a staging step.

> The line figure was first recorded here as 165,573, which was wrong by ~9.6x.
> `git ls-files vendor | xargs wc -l | tail -1` looked authoritative and was not:
> xargs split the 5,338 paths into THREE batches, each printing its own `total`,
> and `tail -1` took only the last batch. git's own
> `diff --shortstat` says 1,586,358 insertions. Same root cause as the other
> measurement slips during this work - taking the first or last match instead of
> the aggregate.

`internal/panel/docs.go` compiles against the docs model for the live `/docs` page, so the
833 lines could not just be deleted. The model was moved out of `catalyst-agentic-docx`'s
`internal/` to an exported `docs/` package, and protonvpn imports it. But that repo is
**private** and protonvpn's CI is a Forgejo runner on a fixed `node:22-bookworm` image with
no GitHub credential — vendoring was the only route that kept the build offline.

**Four routes were tested and all fail identically** with `use of internal package not
allowed`: direct module import, `go mod vendor`, a local `replace` directive, and a
`go.work` workspace. The internal rule is module-scoped and path-based, so no resolution
strategy escapes it. That is why the export had to happen at all.

Unblocked by making the module resolvable without vendoring: public repo, or a runner
credential plus `GOPRIVATE`, or a module proxy.

### TALOS-4knt — a guard that cannot fire

A bare `//` line ends a claim block, and `gofmt` inserts one around any indented span
inside a `//` comment. So `j:`/`f:`/`scope:`/`value:` below it are silently discarded.

Invisible by construction: `claim-justification`, `claim-falsifier` and `claim-scope` all
exempt `asserted` claims, so on those nothing is reported at all. Found on the first real
port to a Go repo — every docsgen example uses `#` carriers, which `gofmt` never touches,
so **Go was untested as a carrier**.

Workaround in use: keep every claim line flush, zero indentation delta.

### TALOS-2a98 — exit 0 while checking nothing

With no `config.yaml` at the `-config` directory, the binary warns, prints `no artifacts
configured`, and **exits 0**. A drift gate wired to it passes forever.

Mitigated in **this repo only** (`651fea76`): a `docs:_require-config` precondition guards
all eight config-passing tasks, `DOCSGEN_CONFIG` is env-sourced, and the path is
absolutized once into `DOCSGEN_CONFIG_ABS` shared by guard and invocations. That fixes the
consumer, not the tool.

Worth recording: the first attempt at that guard **reopened the hole through its own
documented remedy** — it validated a bare path while the invocation passed a
`$PWD`-prefixed one, so an absolute `DOCSGEN_CONFIG` passed the guard and fed the binary a
mangled path. A guard that checks a string the tool never receives is theatre.

## The pattern worth carrying forward

Seven defects found during this work were the same shape: **a check that passes without
checking.** A YAML gate validating only document #1 of a multi-document stream. Two lint
configs that read as protection and were unreachable. A claim block truncated by a blank
comment line. Generated prose telling readers to edit a nonexistent config. A gate passing
with zero artifacts. And the fix for that last one recreating it one layer out.

The habit that caught them was not review — it was **mutation**: break the thing the check
protects and confirm the check goes red. Exit codes were repeatedly the wrong invariant;
what worked was asserting on the thing that would be absent if the check had not run.

---

## Related Issues

<!-- Beads tracking for this doc -->

- TALOS-f0sd — the parent epic, Docs as projection
- TALOS-c0hj — E4 enforcement, which is what makes any of this bite
