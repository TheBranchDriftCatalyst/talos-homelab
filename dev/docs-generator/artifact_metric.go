package main

// The `metric` renderer: a measured number projected into a `metric-<claim-id>` region.
//
// WHY A RENDERER, NOT A NEW BLOCK KIND. claim.go's Value field already says this: a measurement
// IS a claim — `j` is the query that produced it, `f` is what would disagree, `scope` indexes it
// to a world-state, `at` dates it. Reusing that shape is what makes decay free. This file is the
// other half: projecting that ONE measured value into however many places in the tree it is
// quoted, so there is exactly one source of truth and nine (or nine thousand) rendered copies,
// never the reverse.
//
// WHY THE REGION NAME CARRIES THE CLAIM ID, NOT CONFIG. `into: path#anchor` was rejected by
// name in commit 9186397e: a measurement declares what it measured, never where it appears.
// discoverArtifacts' prefix matching is what makes that hold here too — one family (`metric`)
// serves every `metric-<claim-id>` marker anyone ever writes, so adding the TENTH occurrence of
// a number, or the FIRST occurrence of a second metric entirely, costs a marker in a document
// and nothing in config.
//
// WHY DECAY RENDERS, NOT ONLY LINTS. ruleClaimDecayed (claim_rules.go) already reports a decayed
// claim to whoever runs `docsgen claims` — but that is a tool invocation, and the whole point of
// this renderer is that nobody has to run a tool to read a number. A rendered figure that goes
// quietly stale the moment its scope changes is exactly the failure the brief that created this
// file opens with: "29.6 forwarded-port changes/hour while contended" was measured against a
// system deleted the next day, and a reader of the DOCUMENT — not the claims report — is who
// needs to see that before trusting the number. So the decayed branch below still renders the
// value (breaking it still changes the text, which is the acceptance test for "one claim, nine
// regions"), but visibly marks it historical rather than current.
import (
	"fmt"
	"strings"
)

// metricFamily is the literal family name this renderer is registered under in `renderers`. A
// discovered match's region is always `metricFamily + "-" + <claim id>` — discoverArtifacts'
// prefix matching is generic over any family, but THIS renderer's own contract is narrower: it
// only ever reads a region shaped that way, which is what metricClaimID encodes.
const metricFamily = "metric"

// metricClaimID recovers the claim id a metric region names. ok is false for the bare family
// name with no suffix (`metric`, carrying no id to resolve) or any region that is not this
// family's at all — both are config/content errors validateMetricArtifacts catches before this
// is ever called from Generate.
func metricClaimID(region string) (id string, ok bool) {
	id, ok = strings.CutPrefix(strings.TrimSpace(region), metricFamily+"-")
	return id, ok && id != ""
}

// findClaim returns the first claim with the given id. First rather than erroring on a
// duplicate id: ruleClaimContradiction already judges whether two claims sharing an id agree,
// and re-deciding that here would be a second, inconsistent answer to the same question.
func findClaim(claims []Claim, id string) (Claim, bool) {
	for _, c := range claims {
		if c.ID == id {
			return c, true
		}
	}
	return Claim{}, false
}

// isYAMLCarrier reports whether the host file is YAML (the only other carrier this family's
// nine real occurrences land in, besides markdown).
//
// WHY THE RENDERER NEEDS TO KNOW. Markdown's `<!-- ... -->` is already an HTML comment, so
// prose between the markers is ordinary markdown. YAML has no bare-comment syntax at all — a
// `#` is what makes a line a comment, and every line of this family's body must carry one or
// splicing it between two (necessarily `#`-prefixed, per region.go's isMarkerLine) markers would
// leave bare text sitting in the middle of a Kustomization's comment block, which is invalid
// YAML the moment real content follows it. This was caught empirically: the first version of
// this renderer did not carrier-detect, and generating into
// infrastructure/base/vpn-gateway/deployment.yaml spliced an unprefixed markdown sentence
// straight into a `#` comment block. `gate()` did not catch it, because gate() parses the
// rendered bytes as a markdown Doc, and a YAML file's comment block has no meaning to that
// model at all — it is simply never checked as YAML by this tool.
func isYAMLCarrier(spec ArtifactSpec) bool {
	p := strings.ToLower(spec.Path)
	return strings.HasSuffix(p, ".yaml") || strings.HasSuffix(p, ".yml")
}

// metricCommentWidth is the wrap width for a YAML-carrier line, deliberately conservative. The
// repo's yamllint config caps line-length at 120 and runs `--strict` (a warning fails the gate
// same as an error), but spliceRegion reindents the body to match wherever the marker actually
// sits — which this function cannot see before rendering. 72 plus "# " (2) plus a generous
// margin for indentation (up to ~40 columns deep, far past anything this family's real
// occurrences use) still clears 120 with room to spare.
const metricCommentWidth = 72

// commentLines wraps s into `#`-prefixed YAML comment lines at metricCommentWidth, greedy
// word-wrap. A long measurement sentence becomes several short comment lines rather than one
// line yamllint's line-length rule (promoted to a failure under --strict) would reject.
func commentLines(s string) []string {
	words := strings.Fields(s)
	if len(words) == 0 {
		return []string{"#"}
	}
	var lines []string
	cur := words[0]
	for _, w := range words[1:] {
		if len(cur)+1+len(w) > metricCommentWidth {
			lines = append(lines, "# "+cur)
			cur = w
			continue
		}
		cur += " " + w
	}
	lines = append(lines, "# "+cur)
	return lines
}

// renderMetric projects one claim's value into its region.
//
// validateMetricArtifacts has already confirmed, for every artifact Generate actually walks,
// that the region names a real claim with a non-empty value — so the two defensive branches
// below (bad region shape, missing claim) exist for a caller that skips that validation, chiefly
// a unit test calling this directly. They render a visible complaint rather than an empty body
// or a panic, because a renderer that fails silently on a bad region is the one failure mode
// this whole engine exists to refuse.
func renderMetric(ctx *Ctx, spec ArtifactSpec) string {
	claimID, ok := metricClaimID(spec.Region)
	if !ok {
		return fmt.Sprintf("_metric renderer: region `%s` names no claim id_\n", spec.Region)
	}
	claim, found := findClaim(CollectClaims(ctx), claimID)
	if !found {
		return fmt.Sprintf("_metric renderer: no claim %q is recorded_\n", claimID)
	}

	value := cellEscape(strings.TrimSpace(claim.Value))
	basis := string(claim.Mode)
	if claim.At != "" {
		basis += "@" + claim.At
	}
	yaml := isYAMLCarrier(spec)
	bold := func(s string) string {
		if yaml {
			// `**` is markdown-only styling; in a YAML comment it is just two literal
			// asterisks with no meaning, so the YAML form drops it rather than carry dead
			// punctuation.
			return s
		}
		return "**" + s + "**"
	}

	var line string
	if dec, why := claim.Decayed(ctx); dec {
		// The value is still IN the sentence — breaking it still changes what every region
		// renders — but framed as a historical reading, not a current one. A reader should
		// never be able to mistake this for "the number today".
		line = fmt.Sprintf(
			"%s — measured %s, now DECAYED (%s): treat this as history, not a current "+
				"reading. Re-run `%s` and restamp before relying on it.",
			bold(value), basis, why, truncate(claim.J, 64))
	} else {
		line = fmt.Sprintf("%s — measured %s via `%s`", bold(value), basis, truncate(claim.J, 88))
	}
	if !yaml {
		return line + "\n"
	}
	return strings.Join(commentLines(line), "\n") + "\n"
}
