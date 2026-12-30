"""The severity ladder, parsed FROM THE LIVE HELMRELEASE and evaluated in Python.

WHAT THIS IS AND IS NOT
-----------------------
The regexes, their order, their target severities and their guards are read out of
`infrastructure/base/monitoring/v2-otel/alloy/helmrelease.yaml` at import time. They are never
copied into this file. A rule edited in the HelmRelease is a rule this suite immediately tests;
a rule this suite cannot parse is a hard error, not a skip.

The EVALUATOR, however, is Python's `re` standing in for Go's RE2. That is a real and
deliberately-stated limitation: the patterns are production's, the engine is not. It is why
`test_no_re2_incompatible_constructs` exists -- the one divergence that actually bites is a
pattern Python accepts and RE2 rejects, because Alloy then refuses to start and takes metrics,
logs and traces down together.

HOW THE LADDER WORKS (three phases, in this order)
--------------------------------------------------
  1. SETUP      `log.cache["lvl"]` = the body, with ANSI escapes stripped.
  2. PRE-EMPT   A handful of rules that must beat the generic tiers below, because those read
                the OUTER envelope and would otherwise win. This is where the CNPG promotion
                lives (Postgres nests its real severity in `record.error_severity` under an
                outer `level:info`), and where misparses are corrected rather than downgraded.
  3. LADDER     ~38 rules, every one guarded by `log.severity_text == ""`. FIRST MATCH WINS;
                once a line has a severity every later guarded rule is a no-op for it. Tiers
                run structured (logfmt/JSON/Mongo) -> prose -> numeric.
  4. DOWNGRADE  3 rules guarded by `log.severity_text == "error"` instead, demoting specific
                known-benign patterns to warn AFTER the ladder has spoken.

WHY THE LADDER EXISTS AT ALL: ClickStack's collector infers severity with no word boundary, so
"clusterroles" contains "err" and made kyverno emit ~1,688 ERRORs/hour. Its inference is gated
on `severity_number == 0 and severity_text == ""`, so setting the field upstream disables it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
HELMRELEASE = REPO / "infrastructure/base/monitoring/v2-otel/alloy/helmrelease.yaml"

# `set(log.severity_text, "<sev>") where <condition>`
_STMT = re.compile(r"`(set\(log\.severity_text,\s*\"(\w+)\"\)\s+where\s+(.+?))`", re.S)
# IsMatch(log.cache["lvl"], "<pattern>")  -- the pattern is an OTTL string literal
_ISMATCH = re.compile(r'IsMatch\(log\.cache\["lvl"\],\s*"((?:[^"\\]|\\.)*)"\)')
# resource.attributes["x"] == "y"
_ATTR = re.compile(r'resource\.attributes\["([^"]+)"\]\s*==\s*"([^"]+)"')
_GUARD = re.compile(r'log\.severity_text\s*==\s*"(\w*)"')


@dataclass(frozen=True)
class Rule:
    index: int
    severity: str
    """Which severity_text the rule requires before it may fire ("" = unset)."""
    guard: str
    patterns: tuple[str, ...]
    """resource attribute equality predicates, e.g. (("app", "cowrie"),)."""
    attrs: tuple[tuple[str, str], ...]
    negated: tuple[str, ...]
    raw: str

    @property
    def phase(self) -> str:
        return "downgrade" if self.guard == "error" else "ladder"

    def __str__(self) -> str:  # pragma: no cover - diagnostics only
        a = "".join(f"[{k}={v}]" for k, v in self.attrs)
        return f"#{self.index:02d} -> {self.severity:5} {a}{self.patterns[:1]}"


def _unescape(lit: str) -> str:
    r"""OTTL string literal -> the regex Go actually compiles.

    The YAML gives us the literal as written in the config, where a backslash is escaped for
    the OTTL string. `\\b` in the file is the two characters `\b` in the pattern.
    """
    return lit.encode("utf-8").decode("unicode_escape")


def load_rules(path: Path = HELMRELEASE) -> list[Rule]:
    cfg = yaml.safe_load(path.read_text())["spec"]["values"]["alloy"]["configMap"]["content"]
    rules: list[Rule] = []
    for i, m in enumerate(_STMT.finditer(cfg)):
        raw, sev, cond = m.group(1), m.group(2), m.group(3)
        guard_m = _GUARD.search(cond)
        if not guard_m:
            # Every severity rule must declare what it requires. An unguarded set() would
            # clobber whatever the ladder had already decided, from anywhere in the list.
            raise AssertionError(f"severity rule with no severity_text guard: {raw[:160]}")
        # Split negated matches from positive ones so `not IsMatch(...)` is not read as a
        # requirement -- the CNPG rule's sql_state_code exclusion is exactly this shape, and
        # treating it as positive would invert the rule under test.
        negated, positive = [], []
        for pm in _ISMATCH.finditer(cond):
            before = cond[max(0, pm.start() - 5) : pm.start()]
            (negated if before.rstrip().endswith("not") else positive).append(_unescape(pm.group(1)))
        rules.append(
            Rule(
                index=i,
                severity=sev,
                guard=guard_m.group(1),
                patterns=tuple(positive),
                attrs=tuple(_ATTR.findall(cond)),
                negated=tuple(negated),
                raw=raw,
            )
        )
    if not rules:
        raise AssertionError(f"parsed ZERO severity rules from {path} -- the config shape changed")
    return rules


def _fires(rule: Rule, body: str, attrs: dict[str, str], current: str) -> bool:
    if rule.guard != current:
        return False
    for k, v in rule.attrs:
        if attrs.get(k) != v:
            return False
    if not all(re.search(p, body) for p in rule.patterns):
        return False
    if any(re.search(p, body) for p in rule.negated):
        return False
    return True


def classify(body: str, attrs: dict[str, str] | None = None,
             rules: list[Rule] | None = None) -> tuple[str, int | None]:
    """Run the ladder. Returns (severity_text, index of the rule that decided it).

    Mirrors OTTL: statements run in order, each either fires or is a no-op, and a later
    downgrade rule may still change an `error` to `warn`.
    """
    attrs = attrs or {}
    rules = rules if rules is not None else load_rules()
    body = re.sub(r"\x1b\[[0-9;]*m", "", body)  # the replace_pattern() step
    sev, decided_by = "", None
    for rule in rules:
        if _fires(rule, body, attrs, sev):
            sev, decided_by = rule.severity, rule.index
    return sev, decided_by
