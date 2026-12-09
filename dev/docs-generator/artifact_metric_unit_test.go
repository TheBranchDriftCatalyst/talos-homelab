package main

// Unit specs for the `metric` renderer and the validation that gates it.
//
// These exist because a measured number is the acceptance test for the whole discoverable-region
// mechanism: nine hand-typed copies of one value collapse into one claim and nine regions, each
// resolved by a marker found in the tree rather than declared in config. Three properties are
// non-negotiable and each gets its own spec below: the renderer resolves the RIGHT claim, a
// decayed claim renders visibly as decayed rather than silently re-presenting a stale number, and
// breaking the claim's value changes what every region renders.

import (
	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"
)

// metricCtx builds a Ctx carrying exactly one claim, written in frontmatter the way the real
// `port-churn-contention` claim is (docs/02-architecture/vpn-consumer-patterns.md), with its
// scope resolvable against `dates` so Decayed() has something real to compare.
func metricCtx(mode, at, value string, dates map[string]string) *Ctx {
	front := "---\ntype: reference\nstatus: current\ncovers:\n  - repo\nclaims:\n  - id: churn\n    says: a measurement\n    mode: " + mode
	if at != "" {
		front += "\n    at: \"" + at + "\""
	}
	front += "\n    j: some query\n    f: a disagreeing re-run\n    value: " + value +
		"\n    scope:\n      - path:infra/thing\n---\n\n# H\n"
	doc := MakeDoc("d.md", front)
	return &Ctx{Cfg: &Config{}, Docs: []Doc{doc}, Dates: dates, BySlug: map[string]Component{}}
}

var _ = Describe("renderMetric", Label("unit"), func() {
	It("renders the claim's value and basis for a CURRENT (non-decayed) claim", func() {
		ctx := metricCtx("verified", "2026-01-01", "29.6/hour", map[string]string{
			"infra/thing": "2025-06-01T00:00:00Z", // older than the claim: not decayed
		})
		out := renderMetric(ctx, ArtifactSpec{Region: "metric-churn", Path: "README.md"})
		Expect(out).To(ContainSubstring("29.6/hour"))
		Expect(out).To(ContainSubstring("verified@2026-01-01"))
		Expect(out).NotTo(ContainSubstring("DECAYED"))
	})

	It("still renders the value when the claim has DECAYED, but visibly marks it historical — "+
		"breaking the acceptance test 'a decayed metric does not render as a current number' "+
		"would mean deleting the value here, not merely annotating it", func() {
		ctx := metricCtx("verified", "2026-01-01", "29.6/hour", map[string]string{
			"infra/thing": "2026-06-01T00:00:00Z", // newer than the claim: decayed
		})
		out := renderMetric(ctx, ArtifactSpec{Region: "metric-churn", Path: "README.md"})
		Expect(out).To(ContainSubstring("DECAYED"))
		Expect(out).To(ContainSubstring("29.6/hour"), "the value stays IN the sentence")
	})

	It("breaking the claim's value changes the rendered text — the one-claim, nine-region "+
		"acceptance test, exercised directly against the renderer", func() {
		dates := map[string]string{"infra/thing": "2025-06-01T00:00:00Z"}
		before := renderMetric(metricCtx("verified", "2026-01-01", "29.6/hour", dates),
			ArtifactSpec{Region: "metric-churn", Path: "README.md"})
		after := renderMetric(metricCtx("verified", "2026-01-01", "99.9/hour", dates),
			ArtifactSpec{Region: "metric-churn", Path: "README.md"})
		Expect(before).NotTo(Equal(after))
		Expect(after).To(ContainSubstring("99.9/hour"))
	})

	It("wraps the YAML-carrier form into `#`-prefixed lines, because a bare line spliced "+
		"into a YAML comment block is not a comment at all — it is a scalar node that "+
		"corrupts the document the moment real content follows it", func() {
		dates := map[string]string{"infra/thing": "2025-06-01T00:00:00Z"}
		out := renderMetric(metricCtx("verified", "2026-01-01", "29.6/hour", dates),
			ArtifactSpec{Region: "metric-churn", Path: "deployment.yaml"})
		for _, ln := range splitNonEmptyLines(out) {
			Expect(ln).To(HavePrefix("#"), "every line of a YAML-carrier render must be a comment")
		}
		Expect(out).NotTo(ContainSubstring("**"), "markdown bold has no meaning in a YAML comment")
	})

	It("does not wrap the markdown-carrier form, and keeps the bold markup", func() {
		dates := map[string]string{"infra/thing": "2025-06-01T00:00:00Z"}
		out := renderMetric(metricCtx("verified", "2026-01-01", "29.6/hour", dates),
			ArtifactSpec{Region: "metric-churn", Path: "README.md"})
		Expect(out).To(ContainSubstring("**29.6/hour**"))
	})

	It("complains visibly rather than panicking or going silent when the region names no "+
		"claim id — validateMetricArtifacts catches this before Generate ever calls the "+
		"renderer, but a direct caller (a test, chiefly) must not get an empty string back", func() {
		out := renderMetric(&Ctx{Cfg: &Config{}}, ArtifactSpec{Region: "metric", Path: "README.md"})
		Expect(out).To(ContainSubstring("names no claim id"))
	})

	It("complains visibly when the claim id resolves to nothing in the corpus", func() {
		out := renderMetric(&Ctx{Cfg: &Config{}}, ArtifactSpec{Region: "metric-ghost", Path: "README.md"})
		Expect(out).To(ContainSubstring("no claim"))
		Expect(out).To(ContainSubstring("ghost"))
	})
})

func splitNonEmptyLines(s string) []string {
	var out []string
	cur := ""
	for _, r := range s {
		if r == '\n' {
			if cur != "" {
				out = append(out, cur)
			}
			cur = ""
			continue
		}
		cur += string(r)
	}
	if cur != "" {
		out = append(out, cur)
	}
	return out
}

var _ = Describe("metricClaimID", Label("unit"), func() {
	It("recovers the claim id from a well-formed region", func() {
		id, ok := metricClaimID("metric-port-churn-contention")
		Expect(ok).To(BeTrue())
		Expect(id).To(Equal("port-churn-contention"))
	})

	It("rejects the bare family name, which carries no id to resolve", func() {
		_, ok := metricClaimID("metric")
		Expect(ok).To(BeFalse())
	})

	It("rejects a region belonging to a different family entirely", func() {
		_, ok := metricClaimID("inline-docs")
		Expect(ok).To(BeFalse())
	})
})

var _ = Describe("validateMetricArtifacts", Label("unit"), func() {
	baseCtx := func(claimsFrontmatter string) *Ctx {
		doc := MakeDoc("d.md", "---\ntype: reference\nstatus: current\ncovers:\n  - repo\n"+claimsFrontmatter+"---\n\n# H\n")
		return &Ctx{Cfg: &Config{}, Docs: []Doc{doc}, BySlug: map[string]Component{}}
	}
	metricArtifact := func(region string) Artifact {
		return Artifact{Name: "metric:a/README.md", Rel: "a/README.md", Region: region,
			Spec: ArtifactSpec{Renderer: "metric", Region: "metric", Discover: true}}
	}

	It("passes when the region resolves to a claim with a value", func() {
		ctx := baseCtx("claims:\n  - id: churn\n    says: x\n    mode: verified\n    at: \"2026-01-01\"\n    j: q\n    value: 29.6/hour\n    scope: [path:a]\n")
		err := validateMetricArtifacts(ctx, []Artifact{metricArtifact("metric-churn")})
		Expect(err).NotTo(HaveOccurred())
	})

	It("fails naming the file when the region's claim id does not exist", func() {
		ctx := baseCtx("claims:\n  - id: other\n    says: x\n    mode: verified\n    at: \"2026-01-01\"\n    j: q\n    value: 1/hour\n    scope: [path:a]\n")
		err := validateMetricArtifacts(ctx, []Artifact{metricArtifact("metric-churn")})
		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("a/README.md"))
		Expect(err.Error()).To(ContainSubstring("churn"))
	})

	It("fails when the claim exists but carries no value", func() {
		ctx := baseCtx("claims:\n  - id: churn\n    says: x\n    mode: asserted\n    j: q\n    scope: [path:a]\n")
		err := validateMetricArtifacts(ctx, []Artifact{metricArtifact("metric-churn")})
		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("no `value:`"))
	})

	It("fails when the region names no claim id at all (the bare family name)", func() {
		ctx := baseCtx("")
		err := validateMetricArtifacts(ctx, []Artifact{metricArtifact("metric")})
		Expect(err).To(HaveOccurred())
	})

	It("ignores artifacts whose renderer is not `metric` entirely", func() {
		ctx := baseCtx("")
		other := Artifact{Name: "nav:x", Rel: "x.md", Region: "nav",
			Spec: ArtifactSpec{Renderer: "nav"}}
		Expect(validateMetricArtifacts(ctx, []Artifact{other})).NotTo(HaveOccurred())
	})
})
