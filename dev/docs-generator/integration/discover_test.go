package integration_test

// Region discovery, driven end to end through the real binary: a `discover: true` family finds
// its markers by walking the SAME `git ls-files` corpus every other feature here reads, and
// synthesises a region-owned artifact per match — with no `artifacts:` stanza naming the match's
// path.
//
// The target is `platform/secrets-operator/README.md` in the flux-cluster sample: a file no
// existing artifact in that sample's config.yaml touches. A marker pair is appended to it
// AFTER the fixture's commit — editing the CONTENT of an already-tracked path, never adding an
// untracked one, because `git ls-files` only sees paths that were committed and a spec that
// added a new file here would be testing something `git ls-files` was never going to find
// regardless of discovery.

import (
	"strings"

	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"
	"github.com/onsi/gomega/gexec"
)

const (
	discoverTarget = "platform/secrets-operator/README.md"
	discoverOpen   = "<!-- docs:gen:discovered-inline -->"
	discoverClose  = "<!-- /docs:gen:discovered-inline -->"
)

// discoverFamilyStanza is appended before `component-inventory:` in the flux-cluster sample's
// config — a family declaration with NO `path:`, because the whole point is that nothing here
// names platform/secrets-operator/README.md.
const discoverFamilyStanza = "  discovered-inline:\n" +
	"    renderer: folder-readme\n" +
	"    region: discovered-inline\n" +
	"    discover: true\n\n" +
	"  component-inventory:\n" +
	"    path: reference/component-inventory.md\n"

func (f *fixture) addDiscoverableFamily() {
	GinkgoHelper()
	f.editConfig(
		"  component-inventory:\n    path: reference/component-inventory.md\n",
		discoverFamilyStanza)
}

// plantMarker appends a region pair to the target file's EXISTING content, so its frontmatter,
// body and footer stay exactly what the sample declared and only the new section is at risk.
func (f *fixture) plantMarker(body string) {
	GinkgoHelper()
	before := f.read(discoverTarget)
	f.write(discoverTarget, before+"\n## Reference\n\n"+discoverOpen+"\n\n"+body+"\n\n"+discoverClose+"\n")
}

var _ = Describe("region discovery", Label("integration"), func() {

	It("finds a marker with NO config stanza naming its path, and splices it", func() {
		fx := newFixture(fluxCluster)
		fx.addDiscoverableFamily()
		fx.plantMarker("stale placeholder body")
		Expect(fx.read("config.yaml")).NotTo(ContainSubstring("secrets-operator/README"),
			"the fixture must not name the match's path anywhere in config — that is the thing under test")

		res := fx.run("generate")

		Expect(res.Code).To(Equal(0), res.Err)
		Expect(res.Out).To(ContainSubstring(discoverTarget))
		content := fx.read(discoverTarget)
		Expect(content).NotTo(ContainSubstring("stale placeholder body"),
			"the region was not spliced")
		// Everything outside the region is untouched: the frontmatter, the `## Context` section
		// and the `## Tracking` footer the sample seeded.
		Expect(content).To(ContainSubstring("## Context"))
		Expect(content).To(ContainSubstring("## Tracking"))
		Expect(content).To(ContainSubstring("- ORCH-116 — split the secrets slugs"))
	})

	It("second run reports it unchanged and writes nothing — the write-if-changed invariant "+
		"holds for a discovered artifact exactly like a declared one", func() {
		fx := newFixture(fluxCluster)
		fx.addDiscoverableFamily()
		fx.plantMarker("stale placeholder body")
		Expect(fx.run("generate").Code).To(Equal(0))

		before := fx.backdate(discoverTarget)
		res := fx.run("generate")

		Expect(res.Code).To(Equal(0), res.Err)
		Expect(res.Out).To(ContainSubstring("unchanged  " + discoverTarget))
		Expect(fx.modTime(discoverTarget)).To(Equal(before),
			"the file was rewritten despite being byte-identical")
	})

	It("passes `check` on the clean state it just produced", func() {
		fx := newFixture(fluxCluster)
		fx.addDiscoverableFamily()
		fx.plantMarker("stale placeholder body")
		Expect(fx.run("generate").Code).To(Equal(0))

		res := fx.run("check")

		Expect(res.Code).To(Equal(0), res.Err)
		Expect(res.Out).To(ContainSubstring("unchanged  " + discoverTarget))
	})

	It("is an ERROR naming the key when the family's marker is nowhere in the tree, not a "+
		"silent no-op — the same rule a `scope:` or `nav:` enumeration follows", func() {
		fx := newFixture(fluxCluster)
		fx.addDiscoverableFamily()
		// No plantMarker call: the family has nothing to find.
		before := fx.treeHash()

		res := fx.run("generate")

		Expect(res.Session).To(gexec.Exit(2))
		Expect(res.Err).To(ContainSubstring("artifacts.discovered-inline"))
		Expect(res.Err).To(ContainSubstring(discoverOpen))
		Expect(fx.treeHash()).To(Equal(before), "a config error must not write anything")
	})

	It("still produces the EXISTING distinct hard error naming the file when a discovered "+
		"marker is broken — discovery adds a caller to findRegion, it does not relax it", func() {
		fx := newFixture(fluxCluster)
		fx.addDiscoverableFamily()
		fx.plantMarker("stale placeholder body")
		// Delete the closing marker only. The opener is still there, so this file is still a
		// CANDIDATE — the point is that discovery hands it to the same findRegion a declared
		// artifact would, and gets the same "unbalanced" shape back, not a fallback.
		broken := fx.read(discoverTarget)
		fx.write(discoverTarget, removeLine(broken, discoverClose))
		before := fx.read(discoverTarget)

		res := fx.run("generate")

		Expect(res.Session).To(gexec.Exit(2))
		Expect(res.Err).To(ContainSubstring(discoverTarget))
		Expect(res.Err).To(ContainSubstring("unbalanced"))
		Expect(res.Err).To(ContainSubstring("1 opening and 0 closing"))
		// Scoped to the ONE file under test, not the whole tree: Generate's atomicity is
		// per-artifact (the gate runs before that artifact's write), not transactional across
		// the whole run — this sample's OTHER artifacts sort before "discovered-inline" by name
		// and legitimately get written before the loop ever reaches the broken one. That is
		// Generate's existing, documented granularity and nothing discovery changes; the
		// invariant under test is that the file whose markers are broken is never touched.
		Expect(fx.read(discoverTarget)).To(Equal(before),
			"a marker-state error must not write the file whose markers are broken")
	})

	It("rejects `path:` on a discoverable family, naming the key, because a family's members "+
		"are found by their marker and a path here is dead config", func() {
		fx := newFixture(fluxCluster)
		fx.addDiscoverableFamily()
		fx.editConfig(
			"    region: discovered-inline\n    discover: true\n",
			"    region: discovered-inline\n    discover: true\n    path: reference/dead.md\n")

		res := fx.run("generate")

		Expect(res.Session).To(gexec.Exit(2))
		Expect(res.Err).To(ContainSubstring("artifacts.discovered-inline.path"))
	})

	It("existing declared artifacts in the same sample keep working unchanged — discovery is "+
		"additive, never a replacement for what config already declares", func() {
		fx := newFixture(fluxCluster)
		fx.addDiscoverableFamily()
		fx.plantMarker("stale placeholder body")

		res := fx.run("generate")

		Expect(res.Code).To(Equal(0), res.Err)
		Expect(res.Out).To(ContainSubstring(fx.artifactRel()))
		Expect(fx.exists(fx.artifactRel())).To(BeTrue())
		Expect(fx.read(fx.Sample.NavRel)).To(ContainSubstring("dead-links.md"))
	})
})

// removeLine deletes the first occurrence of an exact line (plus its trailing newline) from s.
func removeLine(s, line string) string {
	return strings.Replace(s, line+"\n", "", 1)
}
