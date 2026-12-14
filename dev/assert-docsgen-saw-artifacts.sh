#!/usr/bin/env bash
# Refuse to call a docsgen run a pass when it inspected nothing.
#
# WHY THIS EXISTS. `docsgen` falls back to its built-in defaults -- ZERO artifacts -- for
# any config it cannot load: missing, renamed, unreadable, unparseable, or simply pointed
# at by a path that is subtly wrong. It then prints "no artifacts configured" and EXITS 0.
# A gate that passes by not looking is the worst failure a gate has, because its output
# and its exit code are both indistinguishable from a genuinely clean tree.
#
# Reproduced by hand 2026-12-14: passing `-config` the config FILE instead of its
# DIRECTORY -- the typo the flag name invites -- gave exactly that. Nothing checked, exit 0.
#
# The real fix belongs in the tool (TALOS-2a98): a config it cannot load must be a
# non-zero exit, not a default. This is the belt that keeps a silent pass out of a
# BLOCKING gate until then. It costs one grep and it fails CLOSED, so it is worth keeping
# even after the tool is fixed.
#
# Reads the captured run output from $DOCSGEN_OUT (not stdin: the caller has already
# printed it, and re-reading a pipe would consume it).
set -euo pipefail

config_dir="${1:-<unset>}"
out="${DOCSGEN_OUT-}"

if [ -z "$out" ]; then
  echo "assert-docsgen-saw-artifacts: DOCSGEN_OUT is empty -- docsgen produced no output at all." >&2
  exit 1
fi

if printf '%s' "$out" | grep -qiE 'no artifacts configured'; then
  echo "docsgen reported NO ARTIFACTS CONFIGURED -- refusing to call this a pass." >&2
  echo "The config at ${config_dir}/config.yaml could not be loaded when docsgen opened" >&2
  echo "it, so nothing was checked. See TALOS-2a98." >&2
  exit 1
fi

# Every artifact docsgen touches is named on its own line, prefixed by what happened to
# it. Counting those lines is the positive assertion: "the run named at least one
# artifact", which a defaults-fallback run can never satisfy.
#
# ALL FIVE STATUSES, and getting this wrong INVERTS the guard. generate.go emits
# unchanged / written / created / drift / missing. The first version of this script
# counted only unchanged, written and drift -- so a legitimate run whose artifacts were
# all NEW reported "created" for every one of them, matched nothing, and was rejected as
# "ZERO artifacts" immediately after writing them successfully. A guard against hollow
# passes that fails a real run is worse than the hole it closes, because the first thing
# anyone does with a guard that cries wolf is delete it. Keep this list in step with
# generate.go.
named=$(printf '%s\n' "$out" | grep -cE '^(unchanged|written|created|drift|missing)[[:space:]]' || true)
if [ "${named:-0}" -eq 0 ]; then
  echo "docsgen named ZERO artifacts -- refusing to call this a pass." >&2
  echo "Expected at least one 'unchanged'/'written'/'drift' line. Config: ${config_dir}/config.yaml" >&2
  exit 1
fi

echo "docsgen inspected ${named} artifact(s)."
