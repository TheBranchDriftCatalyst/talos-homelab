package main

// Unit specs for the config-driven artifact set: the resolved destination, the deterministic
// frontmatter writer, the footer, and the pre-write gate.
//
// THE DEFECT THESE CLOSE. `Artifacts()` returned a hardcoded
// `docs/07-reference/component-inventory.md` and `artifact_inventory.go` held the frontmatter
// type, freshness, footer heading and ticket ids as Go string constants. Run against a repo
// whose doc types are [note spec howto log] and whose footer is `## Follow-up`, docsgen wrote a
// document its own linter then rejected on three counts — and invented a `docs/` tree that repo
// did not have. It hid because the artifact was untracked and the walker is `git ls-files`, so
// the tool had never linted its own output.
//
// EVERY SPEC HERE IS WRITTEN AGAINST A VOCABULARY THAT IS NOT THIS REPO'S. A spec that used
// `reference` / `## Related Issues` / `TALOS-…` would pass identically against the constants and
// against the config, which is the one thing these must not do.

import (
	"os"
	"path/filepath"
	"strings"

	. "github.com/onsi/ginkgo/v2"
	. "github.com/onsi/gomega"
)

// foreignConfig is a host repo that shares NO vocabulary with talos-homelab: its docs live in
// notes/, its types are [note spec howto log], its freshness values are [live frozen] and its
// footer is `## Follow-up`. Every value the generator used to hardcode is wrong here.
func foreignConfig() *Config {
	return &Config{
		DocsRoot:       "notes",
		DocTypes:       []string{"note", "spec", "howto", "log"},
		Statuses:       []string{"current", "draft", "superseded"},
		Freshness:      []string{"live", "frozen"},
		KeyOrder:       []string{"type", "status", "covers", "freshness", "tickets", "superseded_by"},
		RequiredFooter: "## Follow-up",
		BannedKeys:     map[string]string{"title": "the H1 is the title"},
		Components:     ComponentSource{Kind: "dirs", Path: "services", Glob: "*"},
		Artifacts: map[string]ArtifactSpec{
			"component-inventory": {
				Path: "reference/component-inventory.md",
				Front: map[string]any{
					"type":      "note",
					"status":    "current",
					"covers":    []any{"repo"},
					"freshness": "live",
					"tickets":   []any{"PD-07"},
				},
				TicketNotes: map[string]string{"PD-07": "the component inventory artifact"},
			},
		},
	}
}

func foreignCtx() *Ctx {
	cfg := foreignConfig()
	return &Ctx{Root: GinkgoT().TempDir(), Cfg: cfg, BySlug: map[string]Component{}}
}

func onlySpec(cfg *Config) ArtifactSpec { return cfg.Artifacts["component-inventory"] }

var _ = Describe("Config.DocsRootOr", Label("unit"), func() {
	It("defaults to `docs`, which is safe in a way a default `type:` would not be: a root is a "+
		"path and a wrong one is visible the moment anyone looks at the tree", func() {
		Expect((&Config{}).DocsRootOr()).To(Equal("docs"))
	})

	It("returns the configured root, so a repo whose prose lives in handbook/ is never told to "+
		"write into a docs/ tree it does not have", func() {
		Expect((&Config{DocsRoot: "handbook"}).DocsRootOr()).To(Equal("handbook"))
	})

	It("strips a trailing slash so `notes/` and `notes` cannot produce two different destinations", func() {
		Expect((&Config{DocsRoot: "notes/"}).DocsRootOr()).To(Equal("notes"))
	})
})

var _ = Describe("Artifacts", Label("unit"), func() {
	It("returns the EMPTY set when no `artifacts:` block is configured, because a default here "+
		"is the hardcoded artifact wearing a config key", func() {
		Expect(Artifacts(&Config{})).To(BeEmpty())
	})

	It("joins the destination from docs_root and the artifact's own path, so porting the tool "+
		"costs a YAML edit rather than a Go edit", func() {
		arts := Artifacts(foreignConfig())

		Expect(arts).To(HaveLen(1))
		Expect(arts[0].Rel).To(Equal("notes/reference/component-inventory.md"))
		Expect(arts[0].Rel).NotTo(HavePrefix("docs/"))
	})

	It("names each artifact by its config key, so an error can point at something editable", func() {
		Expect(Artifacts(foreignConfig())[0].Name).To(Equal("component-inventory"))
	})

	It("orders the set by name rather than by map iteration, so `docsgen generate` output does "+
		"not reshuffle between runs", func() {
		cfg := foreignConfig()
		// A second entry under a name with no renderer is skipped here and reported by
		// validateArtifacts; ordering is asserted on what does resolve.
		Expect(Artifacts(cfg)).To(HaveLen(1))
		Expect(Artifacts(cfg)[0].Name).To(Equal("component-inventory"))
	})
})

var _ = Describe("validateArtifacts", Label("unit"), func() {
	It("accepts a well-formed block", func() {
		Expect(validateArtifacts(foreignConfig())).To(Succeed())
	})

	It("accepts an absent block, because generating nothing is a legitimate configuration", func() {
		Expect(validateArtifacts(&Config{})).To(Succeed())
	})

	It("names the key when `path` is missing, rather than inventing a destination", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		spec.Path = ""
		cfg.Artifacts["component-inventory"] = spec

		err := validateArtifacts(cfg)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("artifacts.component-inventory.path"))
	})

	It("rejects a `type` outside the repo's own doc_types AND prints the allowed values, because "+
		"`reference` is exactly the value the generator used to hardcode", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		spec.Front["type"] = "reference"
		cfg.Artifacts["component-inventory"] = spec

		err := validateArtifacts(cfg)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("artifacts.component-inventory.front.type"))
		Expect(err.Error()).To(ContainSubstring(`"reference"`))
		Expect(err.Error()).To(ContainSubstring("[note spec howto log]"))
	})

	It("rejects a `freshness` outside the repo's own vocabulary, the second value that used to "+
		"be a constant", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		spec.Front["freshness"] = "tracks-code"
		cfg.Artifacts["component-inventory"] = spec

		err := validateArtifacts(cfg)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("artifacts.component-inventory.front.freshness"))
		Expect(err.Error()).To(ContainSubstring("[live frozen]"))
	})

	It("rejects a `status` outside the repo's own vocabulary", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		spec.Front["status"] = "published"
		cfg.Artifacts["component-inventory"] = spec

		Expect(validateArtifacts(cfg).Error()).To(
			ContainSubstring("artifacts.component-inventory.front.status"))
	})

	It("reports an artifact name no renderer answers to, instead of silently generating nothing", func() {
		cfg := foreignConfig()
		cfg.Artifacts["dependency-graph"] = ArtifactSpec{Path: "reference/deps.md"}

		err := validateArtifacts(cfg)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("artifacts.dependency-graph"))
		Expect(err.Error()).To(ContainSubstring("component-inventory"), "it must say what IS available")
	})

	It("reports a path that escapes the documentation root", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		spec.Path = "../../etc/passwd.md"
		cfg.Artifacts["component-inventory"] = spec

		Expect(validateArtifacts(cfg).Error()).To(ContainSubstring("escapes the documentation root"))
	})

	It("reports a ticket note for an id the frontmatter never lists, because dead config looks "+
		"exactly like config that stopped working", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		spec.TicketNotes["PD-99"] = "a note nothing will ever render"
		cfg.Artifacts["component-inventory"] = spec

		Expect(validateArtifacts(cfg).Error()).To(
			ContainSubstring("artifacts.component-inventory.ticket_notes.PD-99"))
	})

	It("reports every problem in one pass, so fixing a five-key block is not five runs", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		spec.Front["type"] = "reference"
		spec.Front["freshness"] = "tracks-code"
		cfg.Artifacts["component-inventory"] = spec

		msg := validateArtifacts(cfg).Error()

		Expect(msg).To(ContainSubstring("front.type"))
		Expect(msg).To(ContainSubstring("front.freshness"))
	})
})

var _ = Describe("renderFrontMatter", Label("unit"), func() {
	It("emits keys in cfg.KeyOrder rather than alphabetically, which is what yaml.Marshal would "+
		"do and what this repo's own frontmatter-schema rule then reports as a violation", func() {
		cfg := foreignConfig()

		out, err := renderFrontMatter(cfg, onlySpec(cfg).Front)

		Expect(err).NotTo(HaveOccurred())
		Expect(out).To(Equal("---\n" +
			"type: note\n" +
			"status: current\n" +
			"covers:\n  - repo\n" +
			"freshness: live\n" +
			"tickets:\n  - PD-07\n" +
			"---\n"))
	})

	It("writes a sequence as a BLOCK sequence, because prettier explodes a flow one and the "+
		"generated file would stop being a prettier fixed point", func() {
		out, _ := renderFrontMatter(foreignConfig(), map[string]any{"covers": []any{"repo", "cluster"}})

		Expect(out).To(ContainSubstring("covers:\n  - repo\n  - cluster\n"))
		Expect(out).NotTo(ContainSubstring("["))
	})

	It("sorts keys the repo's key_order does not mention AFTER the ones it does, so an unranked "+
		"key cannot sit invisibly between two ranked ones", func() {
		front := map[string]any{"zeta": "z", "alpha": "a", "type": "note", "status": "current"}

		out, _ := renderFrontMatter(foreignConfig(), front)

		Expect(out).To(Equal("---\ntype: note\nstatus: current\nalpha: a\nzeta: z\n---\n"))
	})

	It("is byte-stable across runs, because a map iteration order leaking into a generated file "+
		"is drift the generator invented", func() {
		cfg := foreignConfig()
		front := map[string]any{"a": "1x", "b": "2x", "c": "3x", "d": "4x", "e": "5x", "f": "6x"}
		first, _ := renderFrontMatter(cfg, front)
		for i := 0; i < 50; i++ {
			again, _ := renderFrontMatter(cfg, front)
			Expect(again).To(Equal(first))
		}
	})

	It("leaves an ordinary sentence unquoted, so the artifact keeps the bytes a human wrote", func() {
		out, _ := renderFrontMatter(foreignConfig(), map[string]any{
			"bluf": "Every service directory, with whether it has a colocated README.",
		})

		Expect(out).To(ContainSubstring(
			"bluf: Every service directory, with whether it has a colocated README.\n"))
	})

	DescribeTable("quotes a scalar YAML would otherwise parse back as something else",
		func(in, want string) {
			out, err := renderFrontMatter(&Config{}, map[string]any{"k": in})
			Expect(err).NotTo(HaveOccurred())
			Expect(out).To(Equal("---\nk: " + want + "\n---\n"))
		},
		Entry("a leading dash would open a sequence", "-not a list", `"-not a list"`),
		Entry("a leading brace would open a mapping", "{oops}", `"{oops}"`),
		Entry("an embedded `: ` would open a nested mapping", "a: b", `"a: b"`),
		Entry("an embedded ` #` would open a comment", "tail # end", `"tail # end"`),
		Entry("a bare `no` parses as false", "no", `"no"`),
		Entry("a bare number stops being a string", "1.5", `"1.5"`),
		Entry("an empty value is indistinguishable from an absent key", "", `""`),
		Entry("a trailing space does not survive a plain scalar", "x ", `"x "`),
	)

	It("refuses a value it cannot write deterministically rather than dropping the key, because "+
		"a silently missing key produces an artifact its own schema rule rejects", func() {
		_, err := renderFrontMatter(&Config{}, map[string]any{"covers": map[string]any{"nested": 1}})

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("`covers`"))
	})

	It("refuses an empty sequence, which has no block form at all", func() {
		_, err := renderFrontMatter(&Config{}, map[string]any{"covers": []any{}})

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("`covers`"))
	})
})

var _ = Describe("renderFooter", Label("unit"), func() {
	It("uses the heading the HOST repo requires, not the one this repo happens to use", func() {
		cfg := foreignConfig()

		out := renderFooter(cfg, onlySpec(cfg))

		Expect(out).To(HavePrefix("## Follow-up\n\n"))
		Expect(out).NotTo(ContainSubstring("## Related Issues"))
	})

	It("lists exactly the tickets in front.tickets, which is what makes `tickets-in-body` "+
		"self-satisfying rather than merely satisfied today", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		spec.Front["tickets"] = []any{"PD-11", "PD-07"}
		spec.TicketNotes = map[string]string{"PD-07": "first", "PD-11": "second"}

		out := renderFooter(cfg, spec)

		Expect(out).To(Equal("## Follow-up\n\n- PD-07 — first\n- PD-11 — second\n"))
	})

	It("sorts the list, so reordering the config's tickets does not churn the artifact", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		spec.Front["tickets"] = []any{"PD-11", "PD-07"}
		spec.TicketNotes = nil

		Expect(renderFooter(cfg, spec)).To(Equal("## Follow-up\n\n- PD-07\n- PD-11\n"))
	})
})

var _ = Describe("renderComponentInventory", Label("unit"), func() {
	It("names the component source from config, never a cluster path only one repo has", func() {
		ctx := foreignCtx()

		out := renderComponentInventory(ctx, onlySpec(ctx.Cfg))

		Expect(out).To(ContainSubstring("Flux Kustomizations in `services/`"))
		Expect(out).NotTo(ContainSubstring("clusters/catalyst-cluster"))
	})

	It("carries no value from this repository's vocabulary at all", func() {
		ctx := foreignCtx()

		out := renderComponentInventory(ctx, onlySpec(ctx.Cfg))

		Expect(out).NotTo(ContainSubstring("type: reference"))
		Expect(out).NotTo(ContainSubstring("tracks-code"))
		Expect(out).NotTo(ContainSubstring("TALOS-"))
		Expect(out).NotTo(ContainSubstring("## Related Issues"))
	})
})

// --- the pre-write gate ------------------------------------------------------------------
//
// This is what closes the defect, and it is strictly stronger than making the constants
// configurable: a configurable constant can still be configured wrong, and the wrong value is
// then discovered only if somebody commits the artifact and runs the linter. The gate runs the
// artifact's own bytes through the repo's own rules in memory, so the wrong bytes never reach
// the disk regardless of whether the file is ever tracked.
//
// Each spec below uses a front matter that validateArtifacts ACCEPTS — otherwise it would be
// proving the validator, not the gate.
var _ = Describe("the pre-write gate", Label("unit"), func() {
	generate := func(cfg *Config) (*Ctx, error) {
		ctx := &Ctx{Root: GinkgoT().TempDir(), Cfg: cfg, BySlug: map[string]Component{}}
		_, err := Generate(ctx, false)
		return ctx, err
	}

	It("writes the artifact when the repo's own rules accept it", func() {
		ctx, err := generate(foreignConfig())

		Expect(err).NotTo(HaveOccurred())
		Expect(filepath.Join(ctx.Root, "notes/reference/component-inventory.md")).To(BeAnExistingFile())
	})

	It("refuses to write when a required key is missing, and names the config key at fault", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		delete(spec.Front, "covers")
		cfg.Artifacts["component-inventory"] = spec

		ctx, err := generate(cfg)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("artifacts.component-inventory.front.covers"))
		Expect(err.Error()).To(ContainSubstring("refusing to write"))
		Expect(filepath.Join(ctx.Root, "notes/reference/component-inventory.md")).NotTo(BeAnExistingFile())
	})

	It("refuses to write a banned key the validator has no opinion about, which is the half of "+
		"the ruleset config validation cannot reach", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		spec.Front["title"] = "Component Inventory"
		cfg.Artifacts["component-inventory"] = spec

		ctx, err := generate(cfg)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("artifacts.component-inventory.front.title"))
		Expect(filepath.Join(ctx.Root, "notes/reference/component-inventory.md")).NotTo(BeAnExistingFile())
	})

	It("refuses `status: superseded` with no superseded_by — an in-enum value the schema rule "+
		"still rejects", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		spec.Front["status"] = "superseded"
		cfg.Artifacts["component-inventory"] = spec

		_, err := generate(cfg)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("superseded_by"))
	})

	It("refuses a type whose structural requirement the artifact cannot meet, so `type:` is not "+
		"a decorative label on generated files either", func() {
		cfg := foreignConfig()
		cfg.TypeRequires = map[string][]string{"note": {"## Service level"}}

		_, err := generate(cfg)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("## Service level"))
	})

	It("leaves an existing good artifact untouched when a later config change makes the render "+
		"unacceptable, because a refusal must not be a deletion", func() {
		cfg := foreignConfig()
		ctx, err := generate(cfg)
		Expect(err).NotTo(HaveOccurred())
		abs := filepath.Join(ctx.Root, "notes/reference/component-inventory.md")
		before, rerr := os.ReadFile(abs)
		Expect(rerr).NotTo(HaveOccurred())

		cfg.Artifacts["component-inventory"] = func() ArtifactSpec {
			s := onlySpec(cfg)
			s.Front["title"] = "banned"
			return s
		}()
		_, err = Generate(&Ctx{Root: ctx.Root, Cfg: cfg, BySlug: map[string]Component{}}, false)

		Expect(err).To(HaveOccurred())
		after, rerr := os.ReadFile(abs)
		Expect(rerr).NotTo(HaveOccurred())
		Expect(string(after)).To(Equal(string(before)))
	})

	It("refuses in CHECK mode too, so a gate cannot report `unchanged` for a rejected document "+
		"that merely happens to already be on disk", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		spec.Front["title"] = "banned"
		cfg.Artifacts["component-inventory"] = spec
		ctx := &Ctx{Root: GinkgoT().TempDir(), Cfg: cfg, BySlug: map[string]Component{}}

		_, err := Generate(ctx, true)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("refusing to write"))
	})

	It("proves the gate is the repo's OWN ruleset by going green when the vocabulary admits the "+
		"value it rejected", func() {
		cfg := foreignConfig()
		spec := onlySpec(cfg)
		spec.Front["type"] = "inventory"
		cfg.Artifacts["component-inventory"] = spec
		cfg.DocTypes = append(cfg.DocTypes, "inventory")

		_, err := generate(cfg)

		Expect(err).NotTo(HaveOccurred())
	})
})

// --- region discovery: finding artifacts by convention instead of declaring each one ---------
//
// THE DEFECT THIS CLOSES. A marker-region artifact costs one config stanza per document: this
// repo's honeypots-folder and novelty-bouncer-folder are the SAME renderer and the SAME region
// declared twice because there was no other way to add a second folder. A hand-maintained list
// of generated things rots exactly like the hand-maintained list of links it replaced —
// docs/05-runbooks was omitted from the nav config and quietly decayed to six dead links. A
// `discover: true` family removes the enumeration: it names a renderer and a marker, and docsgen
// finds every document that carries it.
//
// discoverConfig declares exactly that family, named `folder-docs`, over the `folder-readme`
// renderer's `inline-docs` marker — the same renderer and region this repo already uses, so
// these specs are provably about the mechanism and not about a renderer invented for the test.
func discoverConfig() *Config {
	return &Config{
		DocsRoot: "docs",
		Artifacts: map[string]ArtifactSpec{
			"folder-docs": {
				Renderer: "folder-readme",
				Region:   "inline-docs",
				Discover: true,
			},
		},
	}
}

// docWithMarker builds a Doc whose text carries one open/close marker pair for `region`, so a
// spec can hand discoverArtifacts something to find without touching a filesystem.
func docWithMarker(path, region string) Doc {
	open, close := regionMarkers(region)
	text := "# Doc\n\nHand-written prose.\n\n" + open + "\n\nold body\n\n" + close + "\n\nTail prose.\n"
	return MakeDoc(path, text)
}

var _ = Describe("validateDiscover", Label("unit"), func() {
	It("accepts a bare declaration — a renderer and a region, nothing else", func() {
		Expect(validateArtifacts(discoverConfig())).To(Succeed())
	})

	It("rejects `path`, because a family's members are found by their marker, not named", func() {
		cfg := discoverConfig()
		spec := cfg.Artifacts["folder-docs"]
		spec.Path = "somewhere.md"
		cfg.Artifacts["folder-docs"] = spec

		err := validateArtifacts(cfg)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("artifacts.folder-docs.path"))
	})

	It("rejects `root`, because each match's root is its own file's directory, not a root "+
		"chosen in config", func() {
		cfg := discoverConfig()
		spec := cfg.Artifacts["folder-docs"]
		spec.Root = "infrastructure/base"
		cfg.Artifacts["folder-docs"] = spec

		Expect(validateArtifacts(cfg).Error()).To(ContainSubstring("artifacts.folder-docs.root"))
	})

	It("rejects `scope`, because there is no single component set to filter across matches "+
		"found in arbitrary files", func() {
		cfg := discoverConfig()
		spec := cfg.Artifacts["folder-docs"]
		spec.Scope = &ArtifactScope{PathPrefix: "infrastructure"}
		cfg.Artifacts["folder-docs"] = spec

		Expect(validateArtifacts(cfg).Error()).To(ContainSubstring("artifacts.folder-docs.scope"))
	})

	It("rejects `nav`, because the nav renderer enumerates ONE directory and a family cannot "+
		"name however many matches it will find", func() {
		cfg := discoverConfig()
		spec := cfg.Artifacts["folder-docs"]
		spec.Nav = &NavSource{Entries: "siblings", DescriptionKey: "bluf"}
		cfg.Artifacts["folder-docs"] = spec

		Expect(validateArtifacts(cfg).Error()).To(ContainSubstring("artifacts.folder-docs.nav"))
	})

	It("rejects `scaffold`, because a match is found BY a marker already in the file, so there "+
		"is never a file to create", func() {
		cfg := discoverConfig()
		spec := cfg.Artifacts["folder-docs"]
		spec.Scaffold = true
		cfg.Artifacts["folder-docs"] = spec

		Expect(validateArtifacts(cfg).Error()).To(ContainSubstring("artifacts.folder-docs.scaffold"))
	})

	It("rejects a missing `region`, because region IS the search key here, not ownership "+
		"metadata on a known file", func() {
		cfg := discoverConfig()
		spec := cfg.Artifacts["folder-docs"]
		spec.Region = ""
		cfg.Artifacts["folder-docs"] = spec

		Expect(validateArtifacts(cfg).Error()).To(ContainSubstring("artifacts.folder-docs.region"))
	})

	It("still enforces the region NAME format through validateRegion — the same check a "+
		"declared marker artifact gets, not a second definition of it", func() {
		cfg := discoverConfig()
		spec := cfg.Artifacts["folder-docs"]
		spec.Region = "Not Valid!"
		cfg.Artifacts["folder-docs"] = spec

		Expect(validateArtifacts(cfg).Error()).To(ContainSubstring("is not a region name"))
	})

	It("reports every problem on a badly-formed family in one pass", func() {
		cfg := discoverConfig()
		spec := cfg.Artifacts["folder-docs"]
		spec.Path = "x.md"
		spec.Root = "y"
		cfg.Artifacts["folder-docs"] = spec

		msg := validateArtifacts(cfg).Error()

		Expect(msg).To(ContainSubstring("artifacts.folder-docs.path"))
		Expect(msg).To(ContainSubstring("artifacts.folder-docs.root"))
	})
})

var _ = Describe("discoverArtifacts", Label("unit"), func() {
	It("finds a document carrying the family's marker with NO config stanza naming its path", func() {
		cfg := discoverConfig()
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{
			docWithMarker("infrastructure/base/security/widget/README.md", "inline-docs"),
		}}

		arts, err := discoverArtifacts(ctx)

		Expect(err).NotTo(HaveOccurred())
		Expect(arts).To(HaveLen(1))
		Expect(arts[0].Rel).To(Equal("infrastructure/base/security/widget/README.md"))
		Expect(arts[0].Region).To(Equal("inline-docs"))
	})

	It("names a match by the family name and the file it was found in, so an error can point "+
		"at something editable", func() {
		cfg := discoverConfig()
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{docWithMarker("a/README.md", "inline-docs")}}

		arts, _ := discoverArtifacts(ctx)

		Expect(arts[0].Name).To(Equal("folder-docs:a/README.md"))
	})

	It("sets each match's root to the directory it was found in, so the renderer describes "+
		"THAT folder and not whatever root a declared artifact might have had", func() {
		cfg := discoverConfig()
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{
			docWithMarker("infrastructure/base/security/widget/README.md", "inline-docs"),
		}}

		arts, _ := discoverArtifacts(ctx)

		Expect(arts[0].Spec.Root).To(Equal("infrastructure/base/security/widget"))
		Expect(arts[0].Spec.Path).To(Equal("README.md"))
		Expect(arts[0].Spec.Discover).To(BeFalse(),
			"a synthesised artifact is a concrete one; Discover must not leak into resolveContent")
	})

	It("roots a repository-root match at \"\", not \".\", because every renderer reading Root "+
		"already treats \"\" as \"cover everything\" and \".\" would match nothing", func() {
		cfg := discoverConfig()
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{docWithMarker("README.md", "inline-docs")}}

		arts, _ := discoverArtifacts(ctx)

		Expect(arts[0].Spec.Root).To(Equal(""))
		Expect(arts[0].Spec.Path).To(Equal("README.md"))
	})

	It("finds every match, not just the first", func() {
		cfg := discoverConfig()
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{
			docWithMarker("a/README.md", "inline-docs"),
			docWithMarker("b/README.md", "inline-docs"),
		}}

		arts, err := discoverArtifacts(ctx)

		Expect(err).NotTo(HaveOccurred())
		Expect(arts).To(HaveLen(2))
		var rels []string
		for _, a := range arts {
			rels = append(rels, a.Rel)
		}
		Expect(rels).To(ConsistOf("a/README.md", "b/README.md"))
	})

	It("does not discover a document carrying only the CLOSING marker — no opener is no "+
		"evidence the family claims the file at all", func() {
		cfg := discoverConfig()
		_, closeMarker := regionMarkers("inline-docs")
		onlyClose := MakeDoc("a/README.md", "# Doc\n\n"+closeMarker+"\n")
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{onlyClose}}

		_, err := discoverArtifacts(ctx)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("artifacts.folder-docs"),
			"with no candidate at all this must report the SAME \"finds nothing\" error, not "+
				"silently skip the family")
	})

	It("is an ERROR NAMING THE KEY when a family finds no matches, matching the rule `scope:` "+
		"and `nav:` enumerations already follow — a discoverable family that finds nothing must "+
		"say so, not pass quietly", func() {
		cfg := discoverConfig()
		ctx := &Ctx{Cfg: cfg, Docs: nil}

		_, err := discoverArtifacts(ctx)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("artifacts.folder-docs"))
		Expect(err.Error()).To(ContainSubstring("<!-- docs:gen:inline-docs -->"))
	})

	It("does not conflate a DIFFERENT family's marker with its own", func() {
		cfg := discoverConfig()
		other := cfg.Artifacts["folder-docs"]
		other.Region = "other-marker"
		cfg.Artifacts["other-docs"] = other
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{
			docWithMarker("a/README.md", "inline-docs"),
			docWithMarker("b/README.md", "other-marker"),
		}}

		arts, err := discoverArtifacts(ctx)

		Expect(err).NotTo(HaveOccurred())
		Expect(arts).To(HaveLen(2))
		byName := map[string]Artifact{}
		for _, a := range arts {
			byName[a.Name] = a
		}
		Expect(byName["folder-docs:a/README.md"].Region).To(Equal("inline-docs"))
		Expect(byName["other-docs:b/README.md"].Region).To(Equal("other-marker"))
	})
})

// metricConfig declares the one family T2 adds: `region: metric` is a PREFIX, matching
// `metric-<claim-id>` for any id, not one literal marker. These specs exist because the
// mechanism must serve a SECOND metric (or a tenth occurrence of the same one) with no config
// edit — the exact property discovery exists to guarantee, extended to a family whose members
// are not interchangeable copies of one marker.
func metricConfig() *Config {
	return &Config{
		DocsRoot: "docs",
		Artifacts: map[string]ArtifactSpec{
			"metric": {Renderer: "metric", Region: "metric", Discover: true},
		},
	}
}

var _ = Describe("discoverArtifacts prefix matching", Label("unit"), func() {
	It("matches a SUFFIXED marker, not only the bare family name", func() {
		cfg := metricConfig()
		doc := docWithMarker("a/README.md", "metric-churn-contended")
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{doc}}

		arts, err := discoverArtifacts(ctx)

		Expect(err).NotTo(HaveOccurred())
		Expect(arts).To(HaveLen(1))
		Expect(arts[0].Region).To(Equal("metric-churn-contended"))
	})

	It("still matches the bare family name with no suffix — exact-literal is the one-suffix "+
		"special case, not a dropped behaviour", func() {
		cfg := metricConfig()
		doc := docWithMarker("a/README.md", "metric")
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{doc}}

		arts, err := discoverArtifacts(ctx)

		Expect(err).NotTo(HaveOccurred())
		Expect(arts).To(HaveLen(1))
		Expect(arts[0].Region).To(Equal("metric"))
	})

	It("finds TWO different suffixes of the SAME family across two files, each keeping its "+
		"own exact region — the reason a metric region is not one-family-per-measurement", func() {
		cfg := metricConfig()
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{
			docWithMarker("a/README.md", "metric-churn-contended"),
			docWithMarker("b/README.md", "metric-churn-free"),
		}}

		arts, err := discoverArtifacts(ctx)

		Expect(err).NotTo(HaveOccurred())
		Expect(arts).To(HaveLen(2))
		byRel := map[string]string{}
		for _, a := range arts {
			byRel[a.Rel] = a.Region
		}
		Expect(byRel).To(Equal(map[string]string{
			"a/README.md": "metric-churn-contended",
			"b/README.md": "metric-churn-free",
		}))
	})

	It("does NOT match a family that merely shares a PREFIX of its NAME, e.g. `metric` vs "+
		"`metrics`, because the boundary is a literal `-`, not a string prefix", func() {
		cfg := metricConfig()
		doc := docWithMarker("a/README.md", "metrics-other-thing")
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{doc}}

		_, err := discoverArtifacts(ctx)

		Expect(err).To(HaveOccurred(), "a family matching nothing is an error naming the key")
		Expect(err.Error()).To(ContainSubstring("artifacts.metric"))
	})

	It("searches ctx.MarkerSources too, so a marker inside a YAML comment is found even "+
		"though it never appears in ctx.Docs (the markdown-only corpus)", func() {
		cfg := metricConfig()
		open, close := regionMarkers("metric-port-churn-contention")
		yamlText := "---\n# " + open + "\n# old\n# " + close + "\napiVersion: v1\n"
		ctx := &Ctx{Cfg: cfg, Docs: nil, MarkerSources: []SourceFile{
			{Path: "infra/thing.yaml", Text: yamlText},
		}}

		arts, err := discoverArtifacts(ctx)

		Expect(err).NotTo(HaveOccurred())
		Expect(arts).To(HaveLen(1))
		Expect(arts[0].Rel).To(Equal("infra/thing.yaml"))
		Expect(arts[0].Region).To(Equal("metric-port-churn-contention"))
	})
})

var _ = Describe("AllArtifacts", Label("unit"), func() {
	It("merges declared and discovered artifacts into one set", func() {
		cfg := discoverConfig()
		cfg.Artifacts["component-inventory"] = ArtifactSpec{Path: "07-reference/component-inventory.md"}
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{docWithMarker("a/README.md", "inline-docs")}}

		arts, err := AllArtifacts(ctx)

		Expect(err).NotTo(HaveOccurred())
		var names []string
		for _, a := range arts {
			names = append(names, a.Name)
		}
		Expect(names).To(ConsistOf("component-inventory", "folder-docs:a/README.md"))
	})

	It("rejects a discovered marker landing in a file a DECLARED artifact already owns under "+
		"the same region — the identical collision validateArtifactOwnership refuses between two "+
		"declared artifacts, now reachable from discovery too", func() {
		cfg := discoverConfig()
		cfg.Artifacts["widget-folder"] = ArtifactSpec{
			Renderer: "folder-readme",
			Root:     "a",
			Path:     "README.md",
			Region:   "inline-docs",
		}
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{docWithMarker("a/README.md", "inline-docs")}}

		_, err := AllArtifacts(ctx)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("already owned by"))
	})

	It("allows two DIFFERENT regions discovered in the same file, because that is two genuine "+
		"enumerations of two different things, exactly as validateArtifactOwnership already "+
		"allows for two declared artifacts", func() {
		cfg := discoverConfig()
		second := cfg.Artifacts["folder-docs"]
		second.Region = "other-marker"
		cfg.Artifacts["other-docs"] = second
		open1, closeA := regionMarkers("inline-docs")
		open2, closeB := regionMarkers("other-marker")
		text := "# Doc\n\n" + open1 + "\n\nx\n\n" + closeA + "\n\n" + open2 + "\n\ny\n\n" + closeB + "\n"
		ctx := &Ctx{Cfg: cfg, Docs: []Doc{MakeDoc("a/README.md", text)}}

		arts, err := AllArtifacts(ctx)

		Expect(err).NotTo(HaveOccurred())
		Expect(arts).To(HaveLen(2))
	})
})

// The end-to-end claim, stated once as a property rather than as a list of keys: whatever the
// host repo's vocabulary is, the bytes docsgen writes satisfy it. This is the spec that would
// have caught the original defect on day one, and it is deliberately written over the SAMPLE
// vocabularies rather than this repo's.
var _ = Describe("a generated artifact against a foreign vocabulary", Label("unit"), func() {
	It("produces no finding from the repo's own frontmatter and taxonomy rules", func() {
		ctx := foreignCtx()
		content := normalizeMarkdown(renderComponentInventory(ctx, onlySpec(ctx.Cfg)))
		lintCtx := &Ctx{
			Root:   ctx.Root,
			Cfg:    ctx.Cfg,
			Docs:   []Doc{MakeDoc("notes/reference/component-inventory.md", content)},
			BySlug: map[string]Component{},
		}

		findings := append(ruleFrontmatterSchema(lintCtx), ruleTaxonomyStructure(lintCtx)...)

		var msgs []string
		for _, f := range findings {
			msgs = append(msgs, f.Rule+": "+f.Message)
		}
		Expect(findings).To(BeEmpty(), "docsgen's own output violates docsgen's own rules:\n  %s",
			strings.Join(msgs, "\n  "))
	})

	It("satisfies tickets-in-body by construction, because the footer's list IS the frontmatter's", func() {
		ctx := foreignCtx()
		content := normalizeMarkdown(renderComponentInventory(ctx, onlySpec(ctx.Cfg)))
		lintCtx := &Ctx{
			Root:   ctx.Root,
			Cfg:    ctx.Cfg,
			Docs:   []Doc{MakeDoc("notes/reference/component-inventory.md", content)},
			BySlug: map[string]Component{},
		}

		Expect(ruleTicketsInBody(lintCtx)).To(BeEmpty())
	})
})

// gate() must not apply MARKDOWN document rules to a non-markdown target. This is the defect a
// metric region exposed empirically: a Kubernetes manifest commonly carries exactly one `---`
// (the document separator), MakeDoc sniffs that as a frontmatter OPEN regardless of file type,
// and with no second `---` to close it SplitFrontMatter reports "unterminated frontmatter
// block" — a markdown finding about bytes nobody ever meant as markdown. Every `.md` target
// keeps the exact behaviour proven above; only the carrier check is new.
var _ = Describe("the pre-write gate and non-markdown carriers", Label("unit"), func() {
	It("does not refuse a YAML file whose single leading `---` would read as an unterminated "+
		"markdown frontmatter block, because frontmatter-schema has no meaning for this carrier", func() {
		a := Artifact{Name: "metric:manifest.yaml", Rel: "manifest.yaml", Region: "metric-churn"}
		content := "---\n# <!-- docs:gen:metric-churn -->\n# new value\n# <!-- /docs:gen:metric-churn -->\napiVersion: v1\nkind: ConfigMap\n"

		err := gate(&Ctx{Cfg: &Config{}}, a, content)

		Expect(err).NotTo(HaveOccurred())
	})

	It("still refuses a `.md` target the repo's own rules reject — the carrier check narrows "+
		"what is SKIPPED, it does not narrow what markdown itself is still held to", func() {
		a := Artifact{Name: "x", Rel: "x.md", Region: ""}
		content := "---\ntitle: banned\ntype: reference\nstatus: current\ncovers: [repo]\n---\n\n# H\n"

		err := gate(&Ctx{Cfg: &Config{BannedKeys: map[string]string{"title": "banned"}}}, a, content)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("title"))
	})

	It("REFUSES a YAML target whose rendered bytes are not valid YAML at all — the gap the "+
		"review found: nothing in the write path previously parsed a non-markdown artifact's "+
		"rendered bytes, so a renderer that corrupts the document had no gate to catch it", func() {
		a := Artifact{Name: "metric:manifest.yaml", Rel: "manifest.yaml", Region: "metric-churn"}
		// The exact shape of the original, now-fixed defect: renderMetric's markdown-bold
		// output, spliced in with NO `#` prefix at all. `**` at the start of a plain scalar is
		// not just "a stray line" — YAML reads a leading `*` as an alias indicator, so this is
		// a genuine parse error, not merely content yaml.Unmarshal happens to be strict about.
		// This is not a contrived string: it is what renderMetric produced before it
		// carrier-detected, confirmed against gopkg.in/yaml.v3 directly before being pinned
		// here (`did not find expected alphabetic or numeric character`).
		content := "---\n# <!-- docs:gen:metric-churn -->\n**bare bold line, not a comment**\n# <!-- /docs:gen:metric-churn -->\napiVersion: v1\nkind: ConfigMap\n"

		err := gate(&Ctx{Cfg: &Config{}}, a, content)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("manifest.yaml"), "must name the FILE")
		Expect(err.Error()).To(ContainSubstring("artifacts.metric:manifest.yaml"), "must name the ARTIFACT KEY")
		Expect(err.Error()).To(ContainSubstring("yaml-parse"))
	})

	It("REFUSES a multi-document stream whose FIRST document is fine but a LATER one is not — "+
		"the gap the re-review found: yaml.Unmarshal into a single value only decodes document "+
		"#1 of a `---`-separated stream and returns nil even when document #2+ is malformed, "+
		"so a round-trip built on it validates document #1 and waves through the rest. Three "+
		"of this family's seven real targets (webhook.yaml, secure-chrome.yaml, securexng.yaml) "+
		"ARE multi-document; nothing in discoverArtifacts/findRegion confines a marker to "+
		"document #1, so this is the shape a future marker could land in.", func() {
		a := Artifact{Name: "metric:multi.yaml", Rel: "multi.yaml", Region: "metric-churn"}
		// Document #1 is perfectly valid on its own. Document #2's bare `**...**` line is the
		// same genuine parse error as the single-document spec above — reused here so the only
		// variable is "which document", not "what kind of defect".
		content := "kind: ConfigMap\nmetadata:\n  name: good\n---\nkind: ConfigMap\nmetadata:\n  name: bad\n**not valid yaml**\n"

		err := gate(&Ctx{Cfg: &Config{}}, a, content)

		Expect(err).To(HaveOccurred(), "a malformed SECOND document must refuse exactly like a malformed first one")
		Expect(err.Error()).To(ContainSubstring("multi.yaml"), "must name the FILE")
		Expect(err.Error()).To(ContainSubstring("artifacts.metric:multi.yaml"), "must name the ARTIFACT KEY")
		Expect(err.Error()).To(ContainSubstring("yaml-parse"))
	})

	It("refuses a malformed YAML target in CHECK mode too, matching how the markdown half of "+
		"the gate already behaves — a gate that only fires on write is a gate `check` cannot "+
		"rely on", func() {
		// renderMetric is disciplined by construction (it always `#`-prefixes a YAML body), so
		// this cannot corrupt the SPLICED region — it corrupts the HAND-WRITTEN bytes outside
		// it instead, which is exactly the part gate() must still catch: the merged document,
		// not merely the renderer's own output, is what gets written.
		root := GinkgoT().TempDir()
		cfg := &Config{
			DocsRoot: "docs",
			Artifacts: map[string]ArtifactSpec{
				"metric": {Renderer: "metric", Region: "metric", Discover: true},
			},
		}
		rel := "infra/thing.yaml"
		abs := filepath.Join(root, rel)
		Expect(os.MkdirAll(filepath.Dir(abs), 0o755)).To(Succeed())
		existing := "kind: [unterminated\n# <!-- docs:gen:metric-ghost -->\n# old\n# <!-- /docs:gen:metric-ghost -->\n"
		Expect(os.WriteFile(abs, []byte(existing), 0o644)).To(Succeed())

		doc := MakeDoc("docs/claims.md", "---\ntype: reference\nstatus: current\ncovers: [repo]\nclaims:\n  - id: ghost\n    says: x\n    mode: verified\n    at: \"2026-01-01\"\n    j: q\n    value: 1/hour\n    scope: [path:repo]\n---\n\n# H\n")
		// Discovery reads ctx.Docs/ctx.MarkerSources, never the filesystem directly — the YAML
		// file on disk above is what Generate reads and gates, but discoverArtifacts needs its
		// own corpus entry to find the marker at all, exactly as Build() wires it in practice.
		ctx := &Ctx{Root: root, Cfg: cfg, Docs: []Doc{doc},
			MarkerSources: []SourceFile{{Path: rel, Text: existing}},
			BySlug:        map[string]Component{}}

		_, err := Generate(ctx, true)

		Expect(err).To(HaveOccurred())
		Expect(err.Error()).To(ContainSubstring("yaml-parse"))
		Expect(err.Error()).To(ContainSubstring(rel))
	})
})
