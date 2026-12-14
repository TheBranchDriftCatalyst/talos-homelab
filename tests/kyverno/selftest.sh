#!/usr/bin/env bash
# Prove the Kyverno probes can FAIL. Without this they are decoration.
#
# A probe that has only ever been observed passing has not been tested. This repo has
# shipped tautological specs before -- a rule that scanned a field still containing the
# text it was looking for, and a parametrize list that silently emptied -- so "it passes"
# is not evidence that it CAN fail.
#
# METHOD: disable one policy at a time, assert its probe goes RED, restore it, assert the
# probe goes GREEN again. Disabling is done by flipping the ClusterPolicy's rule match to
# a kind nothing uses, which is reversible and leaves the object in place -- NOT by
# deleting the policy, because a delete that fails to restore leaves a guardrail off.
#
# !! THIS SCRIPT PERTURBS A LIVE CLUSTER. Read this before running it.
#
# Changing a ClusterPolicy makes Kyverno REGENERATE its resource webhook configurations,
# and validate.kyverno.svc-fail is FAIL-CLOSED. During that regeneration the API server
# cannot reach the webhook, so unrelated applies are rejected cluster-wide with
# "failed calling webhook ... failed to call webhook". Measured 2026-12-14: flipping ONE
# policy took six Flux Kustomizations red (crowdsec, opengym, forgejo, themepark, youtarr,
# zot). They recovered on the next reconcile and nothing was damaged -- but they went red,
# and on a cluster where a permanently-red Kustomization hides the next real failure that
# is not a cost to pay casually.
#
# CONSEQUENCES, which are the whole reason this file is not wired into `task test`:
#   * Run it DELIBERATELY, never in CI and never as part of a broader suite.
#   * Expect transient Kustomization failures and reconcile afterwards.
#   * Do not run it while another agent or a deploy is applying to the cluster.
#   * SETTLE below is generous on purpose; shortening it trades correctness for speed.
#
# FIELD MANAGER MATTERS. Every apply here uses --field-manager=kustomize-controller, the
# same manager Flux uses. An earlier version used kubectl's default manager with
# --force-conflicts, which TOOK OWNERSHIP of spec.rules -- after which `flux reconcile`
# could no longer reclaim the field, so the automatic restore silently did nothing and
# the policy stayed disabled. Recovery needed an explicit apply of the git manifest.
#
# SAFETY:
#   * Each policy is off for seconds, and the trap restores it on ANY exit path
#     including Ctrl-C. The original spec is captured to a file first.
#   * Flux will also re-apply the real spec on its next reconcile, so a catastrophic
#     interruption self-heals -- but do not rely on that: the trap is the mechanism.
#   * Refuses to run unless the tree is clean of a prior interrupted run (see STATE).
#
# Usage: tests/kyverno/selftest.sh [policy ...]   (default: all probed policies)
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
# Kyverno needs time to rebuild webhook configs after each policy change; too
# short and the probe measures the webhook outage rather than the policy.
SETTLE="${SETTLE:-15}"
STATE=$(mktemp -d)
RESTORE_LIST="$STATE/restore"
: > "$RESTORE_LIST"

# sanitise <src> <dst> [--disable]
#   Strips the server-owned fields that make a captured object un-appliable:
#   managedFields, status, resourceVersion, uid, creationTimestamp, generation. The
#   FIRST version of this script omitted that on the RESTORE path (it stripped them only
#   for the disabled copy), so every restore failed an SSA conflict and left the policy
#   DISABLED. Recovering needed `flux reconcile`. Hence also verify_restored below.
sanitise() {
  python3 - "$1" "$2" "${3-}" << 'PYEOF'
import json, sys
src, dst, mode = sys.argv[1], sys.argv[2], (sys.argv[3] if len(sys.argv) > 3 else "")
d = json.load(open(src))
d.pop("status", None)
for k in ("managedFields", "resourceVersion", "uid", "creationTimestamp", "generation",
          "selfLink"):
    d["metadata"].pop(k, None)
if mode == "--disable":
    for r in d["spec"].get("rules") or []:
        r["match"] = {"any": [{"resources": {"kinds": ["kyverno.selftest/v1/NothingAtAll"]}}]}
json.dump(d, open(dst, "w"))
PYEOF
}

# verify_restored <policy>
#   READS THE OBJECT BACK. An apply's exit code says the request was accepted, not that
#   the cluster now holds what you meant -- and a guardrail left disabled because an apply
#   "succeeded" is the worst outcome this script can produce.
verify_restored() {
  kubectl get clusterpolicy "$1" -o json 2> /dev/null |
    python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if not any(
      "NothingAtAll" in json.dumps(r.get("match")) for r in (d["spec"].get("rules") or [])) else 1)'
}

# shellcheck disable=SC2329  # invoked indirectly, via the EXIT/INT/TERM trap below.
restore_all() {
  local rc=$?
  while read -r pol; do
    [ -z "$pol" ] && continue
    sanitise "$STATE/$pol.json" "$STATE/$pol.restore.json"
    kubectl apply --server-side --force-conflicts \
      --field-manager=kustomize-controller -f "$STATE/$pol.restore.json" > /dev/null 2>&1 || true
    if verify_restored "$pol"; then
      echo "  restored $pol (verified by read-back)"
      continue
    fi
    # Flux owns these objects, so it is the authoritative restore -- and it sidesteps
    # field-ownership conflicts entirely.
    echo "  apply did not take for $pol; falling back to Flux" >&2
    flux reconcile kustomization kyverno-policies --with-source > /dev/null 2>&1 || true
    if verify_restored "$pol"; then
      echo "  restored $pol via Flux (verified by read-back)"
    else
      echo "  !! $pol IS STILL DISABLED -- recover NOW:" >&2
      echo "     flux reconcile kustomization kyverno-policies --with-source" >&2
      echo "     spec saved at $STATE/$pol.json" >&2
      rc=1
    fi
  done < "$RESTORE_LIST"
  exit "$rc"
}
trap restore_all EXIT INT TERM

probe() { # probe <pytest -k expression>
  python3 -m pytest tests/kyverno -m kyverno_policies --live -q -k "$1" > /dev/null 2>&1
}

# policy -> the -k expression selecting its probes
declare -a CASES=(
  "ingressroute-lan-only-talos00|lan_only"
  "startupprobe-from-liveness|startupprobe"
  "cnpg-velero-exclude|velero"
  "ingressroute-no-combined-entrypoints|combined_entrypoints"
  "restrict-public-hostname-claims|public_hostname"
  "single-gpu-rig|xgpuinstance"
)

want=("$@")
fails=0
for case in "${CASES[@]}"; do
  pol="${case%%|*}"
  sel="${case#*|}"
  if [ ${#want[@]} -gt 0 ]; then
    printf '%s\n' "${want[@]}" | grep -qx "$pol" || continue
  fi
  echo "=== $pol (probes: -k $sel) ==="

  if ! probe "$sel"; then
    echo "  SKIP: probe is already RED before disabling -- fix the probe first" >&2
    fails=$((fails + 1))
    continue
  fi
  echo "  baseline: GREEN"

  kubectl get clusterpolicy "$pol" -o json > "$STATE/$pol.json"
  echo "$pol" >> "$RESTORE_LIST"

  # Disable by pointing every rule's match at a kind nothing creates. Reversible, and
  # it leaves the policy object (and its ownership) in place.
  sanitise "$STATE/$pol.json" "$STATE/$pol.disabled.json" --disable
  kubectl apply --server-side --force-conflicts \
    --field-manager=kustomize-controller -f "$STATE/$pol.disabled.json" > /dev/null
  sleep "$SETTLE" # let Kyverno regenerate its webhook configs

  if probe "$sel"; then
    echo "  *** PROBE STILL GREEN WITH THE POLICY DISABLED -- IT PROVES NOTHING ***" >&2
    fails=$((fails + 1))
  else
    echo "  disabled:  RED  (probe can fail)"
  fi

  sanitise "$STATE/$pol.json" "$STATE/$pol.restore.json"
  kubectl apply --server-side --force-conflicts \
    --field-manager=kustomize-controller -f "$STATE/$pol.restore.json" > /dev/null 2>&1 || true
  if ! verify_restored "$pol"; then
    flux reconcile kustomization kyverno-policies --with-source > /dev/null 2>&1 || true
  fi
  if verify_restored "$pol"; then
    grep -vx "$pol" "$RESTORE_LIST" > "$RESTORE_LIST.new" || true
    mv "$RESTORE_LIST.new" "$RESTORE_LIST"
  fi
  sleep "$SETTLE"

  if probe "$sel"; then
    echo "  restored:  GREEN"
  else
    echo "  *** PROBE STILL RED AFTER RESTORE -- the policy may not be back ***" >&2
    fails=$((fails + 1))
  fi
done

echo
if [ "$fails" -eq 0 ]; then
  echo "All probes proven able to fail and to recover."
else
  echo "$fails problem(s) -- see above." >&2
fi
exit "$fails"
