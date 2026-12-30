"""Audit of the Alloy severity ladder.

The ladder decides what counts as an error for the entire cluster, so a defect in it is not a
cosmetic grading problem -- it is a silent change to every error metric, dashboard and alert
that reads SeverityText. Two real incidents motivate this suite:

  * 1,487,933 Postgres ERROR/FATAL lines in 7d were stored as `info`, because CNPG nests the
    real severity under an outer `level:info` envelope and the structured tier read the
    envelope. Invisible for the life of the deployment.
  * Grading changed on 2026-12-29 and the cluster-wide error COUNT rose as a result, with
    nothing having got worse -- traefik's total volume fell 27% while its error count rose 8x.
    A count that moves because the definition moved is non-comparable across the change, and
    nothing in the stack said so.

WHAT IS AND IS NOT UNDER TEST. Rules, order, targets and guards are parsed from the live
HelmRelease (see ladder.py). The evaluator is Python `re` standing in for Go RE2 -- production's
patterns, not production's engine. `test_no_re2_incompatible_constructs` covers the divergence
that actually breaks things.
"""
from __future__ import annotations

import re

import pytest

from ladder import Rule, classify, load_rules

pytestmark = pytest.mark.severity


@pytest.fixture(scope="module")
def rules() -> list[Rule]:
    return load_rules()


# ---------------------------------------------------------------------------------------------
# CORPUS. Each entry: (label, body, resource-attrs, expected severity).
#
# These are SHAPES OF REAL LINES -- taken from the incidents the HelmRelease comments document --
# not strings reverse-engineered from the patterns they exercise. A fixture derived from the
# regex under test proves only that the regex equals itself.
# ---------------------------------------------------------------------------------------------
CORPUS: list[tuple[str, str, dict, str]] = [
    # -- pre-empting tier -----------------------------------------------------------------
    ("cnpg fatal",
     '{"level":"info","logger":"postgres","record":{"error_severity":"FATAL","sql_state_code":"23505","message":"duplicate key"}}',
     {}, "error"),
    ("cnpg error",
     '{"level":"info","logger":"postgres","record":{"error_severity":"ERROR","sql_state_code":"42P01"}}',
     {}, "error"),
    ("cnpg benign shutdown excluded",
     '{"level":"info","logger":"postgres","record":{"error_severity":"FATAL","sql_state_code":"57P01","message":"terminating connection due to administrator command"}}',
     {}, "info"),
    ("cnpg replication signal NOT excluded",
     '{"level":"info","logger":"postgres","record":{"error_severity":"FATAL","sql_state_code":"08P01","message":"replication terminated"}}',
     {}, "error"),
    ("alertmanager-discord delivery success",
     '{"severity":"critical","event": "outgoing_message","status":200}',
     {"app": "alertmanager-discord"}, "info"),
    ("zero-guard json",
     '{"msg":"sweep complete","errors": 0,"ok":true}', {}, "info"),
    ("zero-guard logfmt",
     'msg="swept inventory" mr_ok=True errors=0', {}, "info"),

    # -- structured tier ------------------------------------------------------------------
    ("logfmt error", 'level=error msg="connection refused"', {}, "error"),
    ("logfmt fatal", 'level=fatal msg="cannot bind"', {}, "fatal"),
    ("logfmt warn", 'level=warn msg="retrying"', {}, "warn"),
    ("logfmt info", 'level=info msg="started"', {}, "info"),
    ("logfmt debug", 'level=debug msg="cache hit"', {}, "debug"),
    ("logfmt trace", 'level=trace msg="span"', {}, "trace"),
    ("json severity error", '{"severity":"error","msg":"boom"}', {}, "error"),
    ("mongo shorthand error", '{"t":{"$date":"x"},"s":"E","msg":"socket"}', {}, "error"),
    ("mongo shorthand info", '{"t":{"$date":"x"},"s":"I","msg":"listening"}', {}, "info"),

    # -- prose tier -----------------------------------------------------------------------
    ("python logging error", '2026-12-30 01:02:03 - app.worker - ERROR - task failed', {}, "error"),
    ("python logging warning", '2026-12-30 01:02:03 - app.worker - WARNING - slow', {}, "warn"),
    ("python logging info", '2026-12-30 01:02:03 - app.worker - INFO - ready', {}, "info"),
    ("bracket error", '[2026-12-30] ERROR: upstream timeout', {}, "error"),

    # -- numeric tier ---------------------------------------------------------------------
    ("bunyan 50 = error", '{"level":50,"msg":"request failed"}', {}, "error"),
    ("bunyan 40 = warn", '{"level":40,"msg":"deprecated"}', {}, "warn"),
    ("bunyan 30 = info", '{"level":30,"msg":"ok"}', {}, "info"),

    # -- downgrade tier -------------------------------------------------------------------
    ("sabnzbd deallocator noise",
     'level=error Exception ignored while calling deallocator <socket object>',
     {"app": "sabnzbd"}, "warn"),
    ("cowrie transport noise",
     'level=error Unhandled Error in HoneyPotSSHTransport',
     {"app": "cowrie"}, "warn"),
    ("goblin download timeout",
     'level=error DownloadTimeoutError fetching page',
     {"app_kubernetes_io_name": "goblin-crawler"}, "warn"),

    # -- the regression that started it all -------------------------------------------------
    ("clusterroles must NOT be an error",
     'level=info msg="listing clusterroles for sync"', {}, "info"),
    ("the word error inside a success payload",
     '{"msg":"health ok","error":null,"errors":0}', {}, "info"),
]


@pytest.mark.parametrize("label,body,attrs,expected", CORPUS, ids=[c[0] for c in CORPUS])
def test_corpus_grades_as_expected(label, body, attrs, expected, rules):
    got, by = classify(body, attrs, rules)
    assert got == expected, (
        f"{label}: expected {expected!r}, got {got!r} "
        f"(decided by rule #{by}: {rules[by].raw[:140] if by is not None else 'NO RULE MATCHED'})"
    )


def test_corpus_is_not_empty_or_trivially_skipped():
    """A parametrize over an empty list is a SKIP, and the suite still exits 0.

    Deleting one list literal would otherwise delete this entire audit silently.
    """
    assert len(CORPUS) >= 25, f"corpus shrank to {len(CORPUS)} -- was a block deleted?"


def test_every_rule_parses_with_a_guard(rules):
    """An unguarded `set(log.severity_text, ...)` would clobber the ladder's decision from
    anywhere in the list. Every rule must declare what state it requires."""
    assert len(rules) >= 38, f"only {len(rules)} rules parsed -- the config shape may have changed"
    for r in rules:
        assert r.guard in ("", "error"), f"unexpected guard {r.guard!r} on {r.raw[:120]}"


# Rules with no corpus fixture yet. This list may only ever SHRINK -- a new rule added without
# a fixture pushes the count over the cap and fails the build, which is the point. Writing the
# remaining fixtures is tracked work, not a silent gap.
UNCOVERED_CAP = 23


def test_rule_fixture_coverage_only_improves(rules):
    """Every rule should be decided-by at least one corpus line.

    A rule nothing exercises is either dead (shadowed by an earlier, broader rule) or untested.
    Both read as coverage and neither is. The cap is deliberately a RATCHET rather than a pass:
    reporting "22 uncovered" every run is honest, while asserting zero today would mean
    deleting rules or writing fixtures reverse-engineered from the patterns they test.
    """
    decided = {classify(b, a, rules)[1] for _, b, a, _ in CORPUS}
    uncovered = [r for r in rules if r.index not in decided]
    assert len(uncovered) <= UNCOVERED_CAP, (
        f"{len(uncovered)} rules have no fixture, cap is {UNCOVERED_CAP}. A new rule needs a "
        f"corpus entry:\n" + "\n".join(f"  {r}" for r in uncovered)
    )


def test_loose_keyword_rules_run_last(rules):
    r"""THE STRUCTURAL GUARD AGAINST CROSS-FORMAT CLASHES.

    The ladder is ONE global ordered list applied to every service in the cluster, and the
    bottom of it matches bare keywords -- `(?i)\b(error|err)\b`, `\b[A-Z]\w*(Error|Exception)s?\b`,
    `(?i)\b(errno|traceback|stacktrace)\b`. Those are format-agnostic by construction: they
    will match the word "error" in any service's output, including inside a success message
    ("recovered from TimeoutError", "ErrorBudget: 99%").

    Measured 2026-12-30: 80% of error-graded lines in a 6h window carried NO structured level
    marker, i.e. the loose tier is the DOMINANT decision path, not a rare fallback.

    They are safe only while every format-specific rule runs BEFORE them, so a producer that
    declares its own level always wins. If a loose rule is ever moved up, it starts overriding
    services that were grading themselves correctly -- silently, and across the whole cluster.
    """
    loose, specific, defaults = [], [], []
    for r in rules:
        if r.guard != "":
            continue
        if not r.patterns and not r.attrs:
            # The terminal catch-all: no predicate at all, so everything unmatched lands here.
            # It is not format-specific and it MUST be last; asserted separately below.
            defaults.append(r)
            continue
        pats = " ".join(r.patterns)
        is_loose = any(tok in pats for tok in (
            r"\b(error|err)\b", r"(Error|Exception)s?", r"(errno|traceback|stacktrace)",
            r"\b(fatal|panic|emerg)", r"\b(warn|notice)", r"\b(debug|dbug)", r"\btrace\b"))
        has_format_anchor = any(tok in pats for tok in (
            "level=", '"(level|severity)"', '"s"', " - ", "\\]", "^E[0-9]", "^F[0-9]",
            '"level"\\s*:\\s*', "\\bERR\\b", "\\bWRN\\b", "logger"))
        (loose if (is_loose and not has_format_anchor) else specific).append(r)

    assert len(defaults) == 1, (
        f"expected exactly one terminal catch-all, found {len(defaults)}: {[str(d) for d in defaults]}")
    last_guarded = max(r.index for r in rules if r.guard == "")
    assert defaults[0].index == last_guarded, (
        f"the catch-all default is at #{defaults[0].index} but the last guarded rule is "
        f"#{last_guarded}; every rule below it is unreachable")
    assert loose, "no loose keyword tier found -- parser or config changed shape"
    assert specific, "no format-specific rules found -- parser or config changed shape"
    first_loose = min(r.index for r in loose)
    offenders = [r for r in specific if r.index > first_loose]
    assert not offenders, (
        f"format-specific rule(s) run AFTER the loose keyword tier (which starts at "
        f"#{first_loose}); services that declare their own level will be overridden by bare "
        f"keyword matching:\n" + "\n".join(f"  {r}" for r in offenders)
    )


def test_corpus_has_no_cross_format_ambiguity(rules):
    """No corpus line may be matched by a rule targeting a DIFFERENT severity that sits earlier
    in the ladder than the rule that should decide it.

    This is the clash the ordering guard cannot catch on its own: two format-specific rules for
    different producers whose patterns happen to overlap. Example shape -- a rule written for
    service A's `"s":"E"` Mongo shorthand also matching service B's JSON that happens to contain
    `"s":"E"` as data.
    """
    ladder_only = [r for r in rules if r.guard == ""]
    problems = []
    for label, body, attrs, expected in CORPUS:
        got, decided_by = classify(body, attrs, rules)
        if decided_by is None:
            continue
        # A downgraded line is SUPPOSED to grade error first and be demoted afterwards, so its
        # final severity is not what the ladder phase should have produced. Compare against the
        # ladder's own verdict, or every downgrade fixture reports a false collision.
        if rules[decided_by].guard == "error":
            expected, decided_by = classify(body, attrs, ladder_only)
            if decided_by is None:
                continue
        clean = re.sub(r"\x1b\[[0-9;]*m", "", body)
        for r in rules:
            if r.index >= decided_by or r.guard != "":
                continue
            if r.severity == expected:
                continue
            if r.attrs and any(attrs.get(k) != v for k, v in r.attrs):
                continue
            if r.patterns and all(re.search(p, clean) for p in r.patterns) \
               and not any(re.search(p, clean) for p in r.negated):
                problems.append(
                    f"{label!r}: earlier rule #{r.index} (-> {r.severity}) also matches, but the "
                    f"line should grade {expected}. Only ordering prevents a misgrade here.")
    assert not problems, "cross-format rule collisions:\n" + "\n".join(problems)


def test_no_re2_incompatible_constructs(rules):
    """Go's RE2 has no lookahead, lookbehind or backreferences.

    Python accepts all three, so a rule using one passes every test here and then makes Alloy
    REFUSE TO START in production -- taking metrics, logs and traces down together, because
    Alloy rejects the entire config on a single bad statement.
    """
    banned = {r"(?=": "lookahead", r"(?!": "negative lookahead",
              r"(?<=": "lookbehind", r"(?<!": "negative lookbehind"}
    problems = []
    for r in rules:
        for pat in r.patterns + r.negated:
            for token, name in banned.items():
                if token in pat:
                    problems.append(f"{r}: {name} in {pat!r}")
            if re.search(r"\\[1-9]", pat):
                problems.append(f"{r}: backreference in {pat!r}")
    assert not problems, "RE2 cannot compile these; Alloy would fail to start:\n" + "\n".join(problems)


def test_every_pattern_compiles(rules):
    for r in rules:
        for pat in r.patterns + r.negated:
            try:
                re.compile(pat)
            except re.error as e:
                pytest.fail(f"{r}: uncompilable pattern {pat!r}: {e}")


def test_preempt_rules_precede_the_generic_tiers(rules):
    """ORDER IS THE WHOLE DESIGN. The pre-empting rules exist because the generic structured
    tier reads the OUTER envelope and would otherwise win. If one is ever moved below the
    structured tier, CNPG errors silently revert to `info` -- the exact 1.49M-line defect.
    """
    structured = [r for r in rules if r.guard == "" and any(
        "level=" in p or '"(level|severity)"' in p for p in r.patterns)]
    assert structured, "could not locate the structured tier -- parser or config changed"
    first_structured = min(r.index for r in structured)
    cnpg = [r for r in rules if any('"logger":"postgres"' in p for p in r.patterns)]
    assert cnpg, "the CNPG pre-empting rule is GONE -- 1.49M lines/7d regress to info"
    assert cnpg[0].index < first_structured, (
        f"CNPG rule at #{cnpg[0].index} now runs AFTER the structured tier (#{first_structured}); "
        "the outer level:info envelope will win and Postgres errors vanish again"
    )


def test_downgrades_run_after_the_ladder(rules):
    """A downgrade is gated on severity_text == "error", so it can only work if the ladder has
    already run. One placed before its own promoting rule is inert."""
    ladder_max = max(r.index for r in rules if r.guard == "")
    for r in (x for x in rules if x.guard == "error"):
        assert r.index > ladder_max, f"downgrade {r} runs before the ladder finishes; it is inert"
