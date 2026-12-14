#!/usr/bin/env bash
# Validate $DOCSGEN_CONFIG and print it as an absolute path. Exit 1 if it is unusable.
#
# WHY A SCRIPT AND NOT A TASKFILE VAR. go-task interpolates {{.VAR}} into the script body
# as literal shell SOURCE, so any value reaching a `sh:` block or a `cmd:` string is parsed
# by the shell before a single guard runs. Quoting the interpolation point does not fix
# that -- it only changes which payload wins:
#
#   cfg="{{.DOCSGEN_CONFIG}}"   ->  $(...) is command-substituted outright
#   cfg='{{.DOCSGEN_CONFIG}}'   ->  dev/docsgen-config'$(printf X >&2)'  CLOSES the quote,
#                                   runs the substitution, and then normalizes back to the
#                                   valid default -- so it executes AND passes validation
#
# Both were verified by hand on 2026-12-14; the second is the subtler one, and it is why
# the single-quote fix was not enough. There is no escaping scheme that makes interpolated
# shell source safe, because the value IS code by the time anything can inspect it.
#
# `env:` differs in kind, not degree: go-task resolves the template and sets a real
# environment variable, so the shell never parses the value. Verified with the same probe
# -- "$V" printed [x$(touch /tmp/env_pwned)y] literally and created no file. The value
# therefore arrives here as DATA, and this script is the first and only thing that
# interprets it.
#
# Usage, from a task carrying `env: DOCSGEN_CONFIG`:
#   cfg="$(dev/docsgen-config-path.sh)" || exit 1
set -euo pipefail

cfg="${DOCSGEN_CONFIG-}"

if [ -z "$cfg" ]; then
  echo "DOCSGEN_CONFIG is empty." >&2
  exit 1
fi

# Belt, not braces. The env hand-off above is what makes the value inert; this rejects
# paths that are merely suspicious, so a typo'd or hostile value fails loudly here rather
# than reaching docsgen -- which, given a config it cannot load, reports zero artifacts and
# exits 0 (TALOS-2a98). A newline is included because a multi-line path breaks every
# downstream line-oriented check.
case "$cfg" in
  *'$('* | *'`'* | *';'* | *'&'* | *'|'* | *'>'* | *'<'* | *"'"* | *'"'* | *$'\n'*)
    echo "DOCSGEN_CONFIG contains shell metacharacters, refusing: $cfg" >&2
    exit 1
    ;;
esac

# Absolutized ONCE so the guard that checks the file and the flag passed to the binary can
# never point at two different places. Blindly prefixing "$PWD/" at each call site -- an
# earlier bug -- mangled an already-absolute override into "$PWD/<absolute path>", which
# docsgen could not find, so it fell back to its defaults and still exited 0.
case "$cfg" in
  /*) abs="$cfg" ;;
  *) abs="$PWD/$cfg" ;;
esac

if [ ! -f "$abs/config.yaml" ]; then
  echo "docsgen config not found at $abs/config.yaml" >&2
  echo "DOCSGEN_CONFIG must name the DIRECTORY holding config.yaml, not the file itself." >&2
  echo "Restore it at that path, or set DOCSGEN_CONFIG to wherever it now lives." >&2
  exit 1
fi

printf '%s\n' "$abs"
