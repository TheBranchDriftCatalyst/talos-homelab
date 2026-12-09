package main

// The writing half: render artifacts, normalise them, write them atomically, and verify.
//
// Three properties make generated docs survivable rather than a new source of churn, and all
// three are enforced here rather than left to each renderer:
//
//  1. NO VOLATILE CONTENT. No timestamps, commit SHAs or summary counts in banners. Both
//     pre-existing generators in this repo get that wrong (audit-grafana-dashboards.py writes
//     `Generated: <ISO now>`), which means every run produces a diff, which means the drift
//     gate built on it is noise from day one. Two consecutive runs here are byte-identical.
//
//  2. ONE NORMALISER, SHARED BY generate AND check. If generation and verification format
//     independently they will eventually disagree, and the gate starts failing on files it
//     just wrote. normalizeMarkdown is the single definition of "correct bytes".
//
//  3. WRITE ONLY IF CHANGED, ATOMICALLY. An unchanged artifact leaves the file untouched, so
//     mtime and `git status` stay clean. A changed one goes through a temp file in the SAME
//     directory and a rename, so an interrupted run can never leave a half-written doc.
//     "Unchanged" is decided from bytes actually read: a read that fails for any reason other
//     than "no such file" is an error, never a silent "treat it as absent and write anyway".
//
// The normaliser reimplements prettier's markdown table layout so generated output is a
// prettier FIXED POINT — running prettier over it changes nothing. That keeps generated files
// out of the repo's 611-file prettier backlog instead of adding to it. Equivalence is proven by
// a test that shells out to the real prettier when it is available.
//
// The fixed point holds for the constructs this generator emits, not for every construct a
// human could write; the exceptions are listed under "Known limitations" in README.md. Each is
// handled by declining to touch the block rather than by rewriting it into a shape prettier
// disagrees with, because an untouched block is merely unformatted while a disagreeing one
// oscillates between the two tools forever.

import (
	"errors"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path"
	"path/filepath"
	"regexp"
	"slices"
	"sort"
	"strings"
	"unicode"

	"gopkg.in/yaml.v3"
)

// Artifact is one generated document, resolved from one `artifacts:` entry in config.
//
// TWO OWNERSHIP MODELS, and exactly one of them per file. An artifact with an empty Region owns
// its file end to end. One that names a Region owns only the span between that region's markers
// and copies every other byte through untouched — which is the only way INDEX.md and the
// section navs can be generated at all, because they interleave a link table with editorial
// prose no generator can reproduce.
//
// What must NEVER happen is a file owned both ways, or a marker-owned artifact quietly
// degrading to whole-file ownership when it cannot find its markers. Both delete prose silently.
// region.go refuses instead.
type Artifact struct {
	Name   string // the config key under `artifacts:`, used to name the key at fault
	Rel    string // repo-relative destination: docs_root + spec.path
	Region string // "" for whole-file ownership; otherwise the marker region this artifact owns
	Spec   ArtifactSpec
	Render func(*Ctx) string
}

// renderers is the extension point: a renderer is Go, an artifact is config. Adding a generated
// document to a repo that already has a renderer for it costs a YAML stanza and no Go at all;
// adding a new KIND of document costs a function here plus that stanza.
var renderers = map[string]func(*Ctx, ArtifactSpec) string{
	"component-inventory": renderComponentInventory,
	"nav":                 renderNav,
	"knowledge":           renderKnowledge,
	"folder-readme":       renderFolderReadme,
	"metric":              renderMetric,
}

func rendererNames() []string {
	names := make([]string, 0, len(renderers))
	for n := range renderers {
		names = append(names, n)
	}
	sort.Strings(names)
	return names
}

// Artifacts resolves the DECLARED artifact set — every `artifacts:` entry that names its own
// path. A `discover: true` entry names a marker instead of a path, so it has nothing to resolve
// here; discoverArtifacts finds its matches against the tree, and AllArtifacts is what combines
// the two into the set Generate actually walks.
//
// AN ABSENT `artifacts:` BLOCK YIELDS AN EMPTY SET, and that is the whole point. The previous
// version returned one hardcoded `docs/07-reference/component-inventory.md` regardless of
// config, so porting the tool meant editing Go and every port silently invented a `docs/` tree
// the host repo did not have. A default here would be that bug wearing a config key.
//
// Sorted by name so the result — and therefore `docsgen generate`'s output — does not depend on
// Go's randomised map iteration.
//
// Entries this cannot resolve are SKIPPED rather than guessed at; validateArtifacts turns each
// one into an exit-2 error naming the key, and Generate calls it first. A `discover: true` entry
// is skipped the same way — its empty `path` falls through the existing guard — rather than by a
// special case here, so this function stays exactly what it was before discovery existed.
func Artifacts(cfg *Config) []Artifact {
	names := make([]string, 0, len(cfg.Artifacts))
	for n := range cfg.Artifacts {
		names = append(names, n)
	}
	sort.Strings(names)

	var out []Artifact
	for _, name := range names {
		spec := cfg.Artifacts[name]
		render, known := renderers[cfg.RendererFor(name, spec)]
		if !known || strings.TrimSpace(spec.Path) == "" {
			continue
		}
		out = append(out, Artifact{
			Name:   name,
			Rel:    path.Join(cfg.RootFor(spec), spec.Path),
			Region: strings.TrimSpace(spec.Region),
			Spec:   spec,
			Render: func(ctx *Ctx) string { return render(ctx, spec) },
		})
	}
	return out
}

// AllArtifacts resolves the full set Generate walks: every declared artifact (Artifacts) plus
// one synthesised artifact per match of each discoverable family (discoverArtifacts).
//
// This is the one place the two are merged, so ownership conflicts BETWEEN a declared artifact
// and a discovered one are checked exactly like conflicts between two declared ones — a family
// whose marker lands in a file some other artifact already owns is the same silent-erasure or
// never-converges failure validateArtifactOwnership exists to catch, discovery does not get a
// pass on it just because its half of the collision was found rather than written.
func AllArtifacts(ctx *Ctx) ([]Artifact, error) {
	declared := Artifacts(ctx.Cfg)
	discovered, err := discoverArtifacts(ctx)
	if err != nil {
		return nil, err
	}
	all := make([]Artifact, 0, len(declared)+len(discovered))
	all = append(all, declared...)
	all = append(all, discovered...)
	sort.Slice(all, func(i, j int) bool { return all[i].Name < all[j].Name })
	if problems := ownershipProblems(all); len(problems) > 0 {
		sort.Strings(problems)
		return nil, errors.New("config:\n  " + strings.Join(problems, "\n  "))
	}
	return all, nil
}

// discoverArtifacts finds every match of every `discover: true` family and synthesises one
// region-owned Artifact per match.
//
// The corpus is ctx.Docs — the SAME `git ls-files` walk collect.go already did for every other
// markdown-reading feature in this tool, never a second filesystem walk. The difference is not
// cosmetic: a raw walk here finds the ~10 full repo copies under .claude/worktrees/ that `git
// ls-files` already excludes, and would report (and try to write) every discovered marker once
// per copy.
//
// Matching is PREFIX, not exact-literal: a candidate line, once trimmed (and once a leading `#`
// comment is peeled — see isMarkerLine), must open EITHER the family's own marker
// (`<!-- docs:gen:inline-docs -->`) OR one extended by a suffix of its own
// (`<!-- docs:gen:metric-port-churn-contention -->` for family `metric`). Exact-literal is the
// special case of a suffix set of exactly one, so every pre-existing single-marker family keeps
// matching exactly as before.
//
// THE REASON FOR THE EXTENSION: one declared `discover: true` entry was enough while a family
// had ONE occurrence shape per document (a folder's inline docs, a knowledge index). A measured
// VALUE does not: `metric` covers however many distinct measurements this repo ever writes
// down, each needing its OWN marker so its OWN region can be found and spliced independently,
// and inventing one family per measurement would recreate the hand-maintained list this whole
// mechanism exists to remove — the exact failure discovery was built to stop. Prefix matching
// lets ONE family (`metric`) serve every `metric-<claim-id>` region that ever gets written,
// with no config edit when the next one is.
//
// Matching a line is still deliberately loose about everything AFTER that: whatever state the
// pair is actually in — missing a closer, nested, inverted — is judged later by findRegion
// exactly as it would be for a declared artifact, because discovery adds callers to that
// function and must not relax what it enforces. A closing marker with no opener is the one state
// this test cannot see, and that is correct: with no opener there is no evidence the family
// claims the file at all, so it is not a candidate and the existing declared-artifact path (if
// any) is the only thing that can own it.
//
// THE CORPUS IS ctx.Docs PLUS ctx.MarkerSources, never a second filesystem walk: markdown and
// non-markdown are already collected apart (see MarkerSources' doc comment), and a family like
// `metric` whose nine real matches split across both needs both to find all of them.
//
// Root for a match is the directory containing it — "each match's root is its own file's
// directory", which is the whole reason `root:` is forbidden on a `discover:` entry rather than
// read as a scope to search within.
func discoverArtifacts(ctx *Ctx) ([]Artifact, error) {
	names := make([]string, 0, len(ctx.Cfg.Artifacts))
	for n := range ctx.Cfg.Artifacts {
		names = append(names, n)
	}
	sort.Strings(names)

	var out []Artifact
	var problems []string
	for _, name := range names {
		spec := ctx.Cfg.Artifacts[name]
		if !spec.Discover {
			continue
		}
		family := strings.TrimSpace(spec.Region)
		render, known := renderers[ctx.Cfg.RendererFor(name, spec)]
		if !known || family == "" {
			// Already reported by validateArtifacts (unknown renderer, or validateDiscover's
			// "region missing"); do not pile a second, less specific error on top of it.
			continue
		}

		type regionMatch struct{ rel, region string }
		var matches []regionMatch
		for _, d := range ctx.Docs {
			for _, region := range discoveredRegions(d.Text, family) {
				matches = append(matches, regionMatch{d.Path, region})
			}
		}
		for _, f := range ctx.MarkerSources {
			for _, region := range discoveredRegions(f.Text, family) {
				matches = append(matches, regionMatch{f.Path, region})
			}
		}
		sort.Slice(matches, func(i, j int) bool {
			if matches[i].rel != matches[j].rel {
				return matches[i].rel < matches[j].rel
			}
			return matches[i].region < matches[j].region
		})

		// AN ENUMERATION MATCHING NOTHING IS AN ERROR NAMING THE KEY — the same rule
		// validateArtifactScopes and validateNavRows enforce for `scope:` and `nav:`. A
		// discoverable family that finds no markers must say so, not silently generate nothing
		// and look identical to a family that was never wired up at all.
		if len(matches) == 0 {
			open, _ := regionMarkers(family)
			problems = append(problems, fmt.Sprintf(
				"artifacts.%s: discoverable — no tracked document carries `%s` or a `%s-<suffix>` "+
					"of it, so this family describes nothing; add the marker to a document, or "+
					"remove the family",
				name, open, family))
			continue
		}

		for _, m := range matches {
			// A fresh variable per match so the closure below unambiguously binds to THIS
			// match rather than relying on the reader to know which Go version fixed the old
			// range-variable-capture trap.
			matchSpec := spec
			matchSpec.Discover = false
			matchSpec.Root = discoveredRoot(m.rel)
			matchSpec.Path = path.Base(m.rel)
			matchSpec.Region = m.region
			out = append(out, Artifact{
				Name:   name + ":" + m.rel,
				Rel:    m.rel,
				Region: m.region,
				Spec:   matchSpec,
				Render: func(ctx *Ctx) string { return render(ctx, matchSpec) },
			})
		}
	}
	if len(problems) > 0 {
		sort.Strings(problems)
		return out, errors.New("config:\n  " + strings.Join(problems, "\n  "))
	}
	return out, nil
}

// discoveredRegions returns every DISTINCT region name opened in text whose name is the family
// itself, or the family extended by `-<suffix>` — see discoverArtifacts' prefix-matching comment
// above. A line is a candidate opener exactly when isMarkerLine would accept it as one (bare, or
// `#`-commented) AND its name passes that test; this does not open findRegion to anything looser
// than it already accepts, because findRegion is still what judges whether a candidate's pair is
// actually well-formed.
func discoveredRegions(text, family string) []string {
	seen := map[string]bool{}
	var names []string
	for _, ln := range strings.Split(text, "\n") {
		t := strings.TrimSpace(ln)
		if rest, ok := strings.CutPrefix(t, "#"); ok {
			t = strings.TrimSpace(rest)
		}
		m := discoverMarkerRe.FindStringSubmatch(t)
		if m == nil {
			continue
		}
		name := m[1]
		if name != family && !strings.HasPrefix(name, family+"-") {
			continue
		}
		if !seen[name] {
			seen[name] = true
			names = append(names, name)
		}
	}
	sort.Strings(names)
	return names
}

// discoverMarkerRe recognises an OPENING marker line (not the closer — a closer never starts a
// region, and matching it too would make every family also match its own `/docs:gen:x` close
// line as if it were a second open, double-counting every real region). The name group reuses
// regionNameRe's shape so a discovered name is always one validateRegion would also accept.
var discoverMarkerRe = regexp.MustCompile(`^<!-- docs:gen:([a-z0-9]+(?:-[a-z0-9]+)*) -->$`)

// discoveredRoot is the directory a discovered match's Root is set to: the directory containing
// it, or "" for a match at the repository root. "" rather than "." because every renderer that
// reads Root already treats "" as "cover everything" (blocksUnder, claimsUnder) — the one
// reading consistent with a file that has no narrower folder to speak for.
func discoveredRoot(rel string) string {
	if dir := path.Dir(rel); dir != "." {
		return dir
	}
	return ""
}

// scopeComponents returns the components an artifact covers, in the order it was given them.
//
// This is the ONE definition of "which components does this artifact describe". The renderer
// calls it to build its table and validateArtifactScopes calls it to decide whether that table
// would be empty; if those two ever computed the filter separately, a scope could pass
// validation and still render nothing, which is the exact failure the validation exists to make
// impossible.
func scopeComponents(comps []Component, scope *ArtifactScope) []Component {
	if scope == nil {
		return comps
	}
	out := make([]Component, 0, len(comps))
	for _, c := range comps {
		if scope.Matches(c) {
			out = append(out, c)
		}
	}
	return out
}

// validateArtifacts reports every way the `artifacts:` block is unusable, in one pass.
//
// Every problem names the config key at fault, because the only actionable form of "this
// artifact is misconfigured" is the YAML path a human can go and edit. Reporting them all at
// once rather than stopping at the first matters for a block that is usually written in one
// sitting: fix-run-fix-run over five keys is five builds.
//
// What is NOT here is any defaulting. `type`, `status` and `freshness` have no fallback value;
// an artifact that omits one is caught by the pre-write gate against the repo's own schema rule.
func validateArtifacts(cfg *Config) error {
	names := make([]string, 0, len(cfg.Artifacts))
	for n := range cfg.Artifacts {
		names = append(names, n)
	}
	sort.Strings(names)

	var problems []string
	for _, name := range names {
		spec := cfg.Artifacts[name]
		key := "artifacts." + name
		renderer := cfg.RendererFor(name, spec)
		if _, known := renderers[renderer]; !known {
			// Blame `renderer` when the artifact named one and its own key otherwise, so the
			// error points at the line a human would edit rather than at the one they would not.
			at := key
			if strings.TrimSpace(spec.Renderer) != "" {
				at = key + ".renderer"
			}
			problems = append(problems, fmt.Sprintf(
				"%s: no renderer is named %q; this repo can generate %v", at, renderer, rendererNames()))
			continue
		}
		if spec.Discover {
			// A discoverable family is checked entirely differently from here down: it names a
			// marker, not a location, so every other field below — path, root, scope, nav,
			// front, ticket_notes — either has no meaning for it or actively lies about one.
			// validateRegion is still run for the region-NAME-format and front/ticket_notes
			// checks, which are identical to a declared marker artifact's.
			problems = append(problems, validateDiscover(key, spec)...)
			problems = append(problems, validateRegion(key, spec)...)
			continue
		}
		if strings.TrimSpace(spec.Path) == "" {
			problems = append(problems, key+".path: missing — an artifact with no path has nowhere to go")
			continue
		}
		// `root` moves the artifact out of the documentation tree on purpose — a section
		// inventory belongs beside its manifests. It does NOT move it out of the repository:
		// the destination is joined onto the repo root and then written to, so an escaping root
		// writes wherever it likes on the machine.
		if clean := path.Clean(spec.Root); spec.Root != "" &&
			(path.IsAbs(spec.Root) || clean == ".." || strings.HasPrefix(clean, "../")) {
			problems = append(problems, fmt.Sprintf(
				"%s.root: %q escapes the repository", key, spec.Root))
		}
		// A path is joined onto the artifact's root and then onto the repo root. One that
		// escapes would write outside the documentation tree — or, with a root of its own,
		// outside the directory the artifact claims to document.
		if clean := path.Clean(spec.Path); path.IsAbs(spec.Path) || clean == ".." ||
			strings.HasPrefix(clean, "../") {
			problems = append(problems, fmt.Sprintf(
				"%s.path: %q escapes the documentation root", key, spec.Path))
		}
		// `scope:` with nothing in it is a filter somebody started and did not finish. It
		// cannot be read as "cover everything" — that is what omitting the block means — and
		// reading it that way would turn a half-written filter into a full inventory nobody
		// asked for, in a file named after a section.
		if spec.Scope != nil && strings.Trim(strings.TrimSpace(spec.Scope.PathPrefix), "/") == "" {
			problems = append(problems, fmt.Sprintf(
				"%s.scope.path_prefix: missing — a scope that filters on nothing is not a scope; "+
					"omit `scope:` to cover every component", key))
		}
		problems = append(problems, validateRegion(key, spec)...)
		problems = append(problems, validateNav(cfg, key, renderer, spec)...)
		for _, e := range []struct {
			field   string
			allowed []string
		}{
			{"type", cfg.DocTypes},
			{"status", cfg.Statuses},
			{"freshness", cfg.Freshness},
		} {
			v, present := spec.Front[e.field]
			if !present {
				continue
			}
			s, isString := v.(string)
			if !isString {
				problems = append(problems, fmt.Sprintf(
					"%s.front.%s: must be one of %v, not a %T", key, e.field, e.allowed, v))
				continue
			}
			if len(e.allowed) > 0 && !slices.Contains(e.allowed, s) {
				problems = append(problems, fmt.Sprintf(
					"%s.front.%s: %q is not one of %v", key, e.field, s, e.allowed))
			}
		}
		// A note for a ticket the frontmatter does not list would render nowhere, and dead
		// config is indistinguishable from config that stopped working.
		tickets, _ := StringSlice(spec.Front["tickets"])
		noteIDs := make([]string, 0, len(spec.TicketNotes))
		for id := range spec.TicketNotes {
			noteIDs = append(noteIDs, id)
		}
		sort.Strings(noteIDs)
		for _, id := range noteIDs {
			if !slices.Contains(tickets, id) {
				problems = append(problems, fmt.Sprintf(
					"%s.ticket_notes.%s: not listed in %s.front.tickets, so the note renders nowhere",
					key, id, key))
			}
		}
		if _, err := renderFrontMatter(cfg, spec.Front); err != nil {
			problems = append(problems, fmt.Sprintf("%s.front.%v", key, err))
		}
	}
	problems = append(problems, validateArtifactOwnership(cfg)...)
	if len(problems) == 0 {
		return nil
	}
	return errors.New("config:\n  " + strings.Join(problems, "\n  "))
}

// validateDiscover checks a `discover: true` family declaration: a renderer and a marker to
// search for, and NOTHING that names or narrows a single location. That absence is the entire
// difference from a declared artifact, so each field below is rejected rather than ignored —
// dead config is indistinguishable from config that stopped working, which is the same reasoning
// validateRegion already applies to `front:` on a marker-owned artifact.
func validateDiscover(key string, spec ArtifactSpec) []string {
	var problems []string
	if strings.TrimSpace(spec.Path) != "" {
		problems = append(problems, fmt.Sprintf(
			"%s.path: set on a discoverable family — its members are found by their marker, not "+
				"named by a path; remove it", key))
	}
	if strings.TrimSpace(spec.Root) != "" {
		problems = append(problems, fmt.Sprintf(
			"%s.root: set on a discoverable family — each match's root is its own file's "+
				"directory, not a root chosen in config; remove it", key))
	}
	if spec.Scope != nil {
		problems = append(problems, fmt.Sprintf(
			"%s.scope: set on a discoverable family — there is no single component set to "+
				"filter across matches found in arbitrary files; remove it", key))
	}
	if spec.Nav != nil {
		problems = append(problems, fmt.Sprintf(
			"%s.nav: set on a discoverable family — the nav renderer enumerates ONE directory, "+
				"which a family spanning however many matches it finds cannot name; remove it", key))
	}
	if spec.Scaffold {
		problems = append(problems, fmt.Sprintf(
			"%s.scaffold: set on a discoverable family — scaffolding creates a file that does "+
				"not exist yet, but a match is found BY a marker already in the file, so there is "+
				"never a file to create; remove it", key))
	}
	if strings.TrimSpace(spec.Region) == "" {
		problems = append(problems, fmt.Sprintf(
			"%s.region: missing — a discoverable family is found by its marker, so `region` "+
				"names the marker to search for rather than ownership of an already-known file", key))
	}
	return problems
}

// validateArtifactOwnership rejects two artifacts that would fight over the same bytes.
//
// Two failure shapes, both silent and both destructive:
//
//   - A WHOLE-FILE artifact sharing a destination with anything else. It writes the entire file,
//     so whichever runs second erases the other's work — and because `generate` then reports
//     both as written, and `check` reports whichever ran last as unchanged, the loss never
//     surfaces. There is no such thing as two artifacts owning one file end to end.
//
//   - Two MARKER artifacts naming the same region in the same file. Each splices its own table
//     into the other's span, so `generate` never reaches a fixed point and `check` fails
//     forever on a file it just wrote.
//
// Distinct regions in one file are legitimate and deliberately allowed: an INDEX with a
// sections table and a root-documents table is two enumerations of two different things.
func validateArtifactOwnership(cfg *Config) []string {
	return ownershipProblems(Artifacts(cfg))
}

// ownershipProblems is validateArtifactOwnership's check, over an already-resolved artifact
// list rather than a Config. Declared artifacts have one: Artifacts(cfg) resolves them with no
// need to touch the tree. Discovered ones do not — their existence depends on what markers are
// actually out there — so AllArtifacts calls this directly over the MERGED declared+discovered
// set, which is what makes a discovered marker landing in a file some declared artifact already
// owns exactly as loud a failure as two declared artifacts colliding.
func ownershipProblems(arts []Artifact) []string {
	type owner struct{ name, region string }
	byRel := map[string][]owner{}
	var rels []string
	for _, a := range arts {
		if _, seen := byRel[a.Rel]; !seen {
			rels = append(rels, a.Rel)
		}
		byRel[a.Rel] = append(byRel[a.Rel], owner{a.Name, a.Region})
	}
	sort.Strings(rels)

	var problems []string
	for _, rel := range rels {
		owners := byRel[rel]
		if len(owners) < 2 {
			continue
		}
		seenRegion := map[string]string{}
		for _, o := range owners {
			if o.region == "" {
				problems = append(problems, fmt.Sprintf(
					"artifacts.%s: owns the whole of %s, but %d artifact(s) write that file; a "+
						"whole-file artifact erases everything else written there",
					o.name, rel, len(owners)))
				continue
			}
			if prev, dup := seenRegion[o.region]; dup {
				problems = append(problems, fmt.Sprintf(
					"artifacts.%s.region: `%s` in %s is already owned by artifacts.%s — two "+
						"artifacts splicing into one region never reach a fixed point",
					o.name, o.region, rel, prev))
				continue
			}
			seenRegion[o.region] = o.name
		}
	}
	return problems
}

// validateRegion checks the marker-ownership half of an artifact declaration.
//
// The `front:`/`ticket_notes:` refusal is the load-bearing one. A marker-owned artifact does
// NOT write the file's frontmatter — the file does, and it existed before the artifact did — so
// a `front:` block here is config that renders nowhere. That is worse than merely useless: the
// pre-write gate checks the MERGED document against the repo's schema rule, so the operator
// would see their `front:` apparently validated while the bytes on disk came from somewhere
// else entirely.
func validateRegion(key string, spec ArtifactSpec) []string {
	region := strings.TrimSpace(spec.Region)
	if region == "" {
		return nil
	}
	var problems []string
	if !regionNameRe.MatchString(region) {
		problems = append(problems, fmt.Sprintf(
			"%s.region: %q is not a region name — use lowercase words joined by `-`; the name is "+
				"interpolated into an HTML comment that is then searched for in an existing "+
				"document, so an arbitrary one can match and overwrite arbitrary prose", key, region))
	}
	if len(spec.Front) > 0 {
		problems = append(problems, fmt.Sprintf(
			"%s.front: a marker-owned artifact does not write frontmatter — the file it writes "+
				"into owns its own, and this block would render nowhere", key))
	}
	if len(spec.TicketNotes) > 0 {
		problems = append(problems, fmt.Sprintf(
			"%s.ticket_notes: a marker-owned artifact writes no footer, so these notes render "+
				"nowhere", key))
	}
	return problems
}

// validateNav checks the `nav:` block, and checks that it is attached to the renderer that
// reads it.
//
// Both directions are errors. A `nav` artifact with no block cannot know what to enumerate; a
// block on some other renderer is dead config, which looks exactly like config that stopped
// working.
func validateNav(cfg *Config, key, renderer string, spec ArtifactSpec) []string {
	var problems []string
	if renderer != "nav" {
		if spec.Nav != nil {
			problems = append(problems, fmt.Sprintf(
				"%s.nav: the %q renderer does not read a `nav:` block, so this one renders nowhere",
				key, renderer))
		}
		return problems
	}
	if spec.Nav == nil {
		problems = append(problems, fmt.Sprintf(
			"%s.nav: missing — the nav renderer has nothing to enumerate without it", key))
		return problems
	}
	if entries := strings.TrimSpace(spec.Nav.Entries); !slices.Contains(navEntryKinds(), entries) {
		problems = append(problems, fmt.Sprintf(
			"%s.nav.entries: %q is not one of %v", key, entries, navEntryKinds()))
	}
	// NO DEFAULT. Falling back to some key name would make every description silently degrade
	// to the H1 in a repo that spells it differently, and a silent degradation in the column
	// that carries all the curation is the exact failure this key exists to prevent.
	if strings.TrimSpace(spec.Nav.DescriptionKey) == "" {
		problems = append(problems, fmt.Sprintf(
			"%s.nav.description_key: missing — name the frontmatter key that carries each "+
				"target's one-line summary (this repo's is `bluf`), or every description falls "+
				"back to the H1 without saying so", key))
	} else if len(cfg.KeyOrder) > 0 && !slices.Contains(cfg.KeyOrder, strings.TrimSpace(spec.Nav.DescriptionKey)) {
		problems = append(problems, fmt.Sprintf(
			"%s.nav.description_key: %q is not in key_order %v, so no document in this repo is "+
				"expected to carry it and every description would fall back to the H1",
			key, spec.Nav.DescriptionKey, cfg.KeyOrder))
	}
	if d := strings.TrimSpace(spec.Nav.Dir); d != "" {
		if clean := path.Clean(d); path.IsAbs(d) || clean == ".." || strings.HasPrefix(clean, "../") {
			problems = append(problems, fmt.Sprintf(
				"%s.nav.dir: %q escapes the repository", key, spec.Nav.Dir))
		}
	}
	return problems
}

// validateMetricArtifacts checks that every resolved `metric` match names a claim that actually
// exists, carries a usable value, and is in a modality a decayed-or-current render can trust.
//
// This cannot live in validateArtifacts either, for the identical reason validateArtifactScopes
// cannot: a metric region's claim id comes from a MARKER FOUND IN THE TREE (discoverArtifacts'
// prefix match), not from anything declared in config, so there is nothing to resolve against
// until the corpus has been walked and every claim comment parsed.
func validateMetricArtifacts(ctx *Ctx, artifacts []Artifact) error {
	claims := CollectClaims(ctx)
	var problems []string
	for _, a := range artifacts {
		if ctx.Cfg.RendererFor(a.Name, a.Spec) != metricFamily {
			continue
		}
		claimID, ok := metricClaimID(a.Region)
		if !ok || claimID == "" {
			problems = append(problems, fmt.Sprintf(
				"%s: region `%s` names no claim id — a metric region must be named "+
					"`%s-<claim-id>`", a.Rel, a.Region, metricFamily))
			continue
		}
		claim, found := findClaim(claims, claimID)
		if !found {
			problems = append(problems, fmt.Sprintf(
				"%s: region `%s` names claim %q, which does not exist in the claim corpus — "+
					"write it as `claim(verified@<date>) %s: ...` with a `value:`, or fix the "+
					"marker's suffix", a.Rel, a.Region, claimID, claimID))
			continue
		}
		if strings.TrimSpace(claim.Value) == "" {
			problems = append(problems, fmt.Sprintf(
				"%s: claim %q (%s) has no `value:` — a metric region has nothing to render "+
					"without one", a.Rel, claimID, claim.Ref()))
		}
	}
	if len(problems) == 0 {
		return nil
	}
	sort.Strings(problems)
	return errors.New("config:\n  " + strings.Join(problems, "\n  "))
}

// validateArtifactScopes rejects a scope that matches NO component, naming the key.
//
// This cannot live in validateArtifacts: whether a prefix matches anything is a fact about the
// repository, not about the config, and validateArtifacts deliberately sees only the Config.
//
// AN EMPTY SCOPED INVENTORY IS NEVER WRITTEN. It would render a heading, the prose that
// promises a row per component, and no rows — a document that reads as "this section has
// nothing in it" when it means "your filter is wrong". That is the vacuity failure mode this
// tool exists to remove, and a generator that emits it is doing the same damage as a check that
// silently stops running.
//
// The error names the prefix, the artifact key and how many components were enumerated, because
// "matched nothing" has two very different causes — a typo in the prefix, and a collector that
// found no components at all — and the count is what tells them apart.
func validateArtifactScopes(ctx *Ctx) error {
	var problems []string
	for _, a := range Artifacts(ctx.Cfg) {
		if a.Spec.Scope == nil {
			continue
		}
		if len(scopeComponents(ctx.Components, a.Spec.Scope)) > 0 {
			continue
		}
		problems = append(problems, fmt.Sprintf(
			"artifacts.%s.scope.path_prefix: %q matches none of the %d component(s) docsgen "+
				"enumerated, so %s would be an empty table that reads as \"nothing to report\" "+
				"when it means \"the filter is wrong\"",
			a.Name, a.Spec.Scope.PathPrefix, len(ctx.Components), a.Rel))
	}
	if len(problems) == 0 {
		return nil
	}
	return errors.New("config:\n  " + strings.Join(problems, "\n  "))
}

// validateNavRows rejects a nav whose enumeration finds NOTHING, naming the key.
//
// Same reasoning as validateArtifactScopes, and the same failure it refuses: a nav table with a
// header, a separator and no rows reads as "this section is empty" when it means "`nav.dir` is
// wrong, or `entries:` is the wrong kind, or the repo's `exclude:` swallowed the directory".
// One of those is a fact about the world and three are bugs, and the rendered table cannot tell
// them apart.
//
// It cannot live in validateArtifacts for the same reason: whether a directory holds documents
// is a fact about the repository, and validateArtifacts deliberately sees only the Config.
func validateNavRows(ctx *Ctx) error {
	var problems []string
	for _, a := range Artifacts(ctx.Cfg) {
		if ctx.Cfg.RendererFor(a.Name, a.Spec) != "nav" || a.Spec.Nav == nil {
			continue
		}
		if len(navRows(ctx, a.Spec)) > 0 {
			continue
		}
		problems = append(problems, fmt.Sprintf(
			"artifacts.%s.nav: enumerating %q as %q matched no document, so %s would be a table "+
				"with no rows — which reads as \"this section is empty\" when it means the "+
				"enumeration is wrong",
			a.Name, navDir(ctx.Cfg, a.Spec), strings.TrimSpace(a.Spec.Nav.Entries), a.Rel))
	}
	if len(problems) == 0 {
		return nil
	}
	return errors.New("config:\n  " + strings.Join(problems, "\n  "))
}

// gate runs the artifact's own bytes through the repo's own frontmatter and taxonomy rules
// BEFORE anything is written, and refuses to write on any finding.
//
// This is what actually closes the defect, and it is strictly stronger than making the
// constants configurable. Configurable constants can still be configured wrong — a repo that
// sets `front.type: reference` against a vocabulary of [note spec howto log] gets the identical
// bug back, discovered whenever somebody happens to commit the artifact and run the linter.
// Checking in memory at generation time means the wrong value cannot reach the disk at all,
// whether or not the file is ever tracked, and whether or not anyone ever lints it.
//
// Severity is ignored on purpose. `warn` is a migration affordance for documents that PREDATE
// the taxonomy; a file this tool is writing right now has no history to be grandfathered for.
//
// Only the two rules that judge a document's own bytes are run. broken-links, colocation and
// covers-resolves need the surrounding repository, and the artifact is not on disk yet.
func gate(ctx *Ctx, a Artifact, content string) error {
	// Both rules below judge MARKDOWN document shape — a frontmatter block, a heading
	// structure — which has no meaning for a non-`.md` target. Running them anyway is not
	// merely pointless, it is actively wrong: MakeDoc sniffs ANY leading `---\n` as a
	// frontmatter OPEN regardless of file type, and a Kubernetes manifest commonly has
	// exactly one `---` (the document separator) and no second one to close it, which
	// SplitFrontMatter reports as "unterminated frontmatter block" — a markdown finding about
	// bytes that were never meant to be markdown. This surfaced empirically the first time a
	// `metric` region targeted a YAML manifest: gate() refused to write a file whose comment
	// block was perfectly valid YAML, because the unrelated check it ran does not apply to the
	// carrier at all. Every markdown target keeps exactly the behaviour described below.
	//
	// A non-`.md` target is not EXEMPT from the gate — only from these two markdown-specific
	// rules. gateYAML is the carrier-appropriate replacement; see its own comment for why a
	// check that actually parses the rendered bytes is required here, not merely nice to have.
	if !strings.HasSuffix(a.Rel, ".md") {
		return gateYAML(a, content)
	}
	doc := MakeDoc(a.Rel, content)
	scratch := &Ctx{Root: ctx.Root, Cfg: ctx.Cfg, Docs: []Doc{doc}, BySlug: map[string]Component{}}
	findings := append(ruleFrontmatterSchema(scratch), ruleTaxonomyStructure(scratch)...)
	if len(findings) == 0 {
		return nil
	}
	blame, remedy := blameKey, "fix the named config key(s), or the repo vocabulary they are checked against"
	if a.Region != "" {
		// A marker-owned artifact merges its table into a document it did not write, so the
		// finding is almost always about the prose around it.
		blame = func(*Config, Artifact, string) string { return blameRegion(a) }
		remedy = "fix the document's own frontmatter or structure — a marker-owned artifact " +
			"writes only the region, so this finding is about the file, not about config"
	}
	lines := make([]string, 0, len(findings))
	for _, f := range findings {
		lines = append(lines, fmt.Sprintf("%s: %s [%s]", blame(ctx.Cfg, a, f.Message), f.Message, f.Rule))
	}
	sort.Strings(lines)
	return fmt.Errorf(
		"refusing to write %s — docsgen would be emitting a document its own ruleset rejects:\n  %s\n"+
			"%s",
		a.Rel, strings.Join(lines, "\n  "), remedy)
}

// gateYAML is the non-markdown half of the pre-write gate.
//
// It deliberately does NOT re-apply ruleFrontmatterSchema/ruleTaxonomyStructure — both are
// markdown-document rules with no meaning for YAML, and reinstating them would reopen the exact
// category error gate()'s carrier check exists to close.
//
// What it checks instead is the one property every carrier must have, generalised rather than
// re-litigated rule by rule: the rendered bytes must still be well-formed AS THAT CARRIER — ALL
// of them, not merely the first. `yaml.Unmarshal` into a single value decodes only the FIRST
// document of a `---`-separated stream and returns nil even when a later one is malformed; a
// round-trip built on it would have validated document #1 and waved through 2..N, which is
// worse than no gate at all, because it reads as covered. Three of this family's seven real
// targets (webhook.yaml, secure-chrome.yaml, securexng.yaml) ARE multi-document, so this is not
// a hypothetical: `yaml.NewDecoder` is run in a loop, decoding and discarding one document per
// iteration, until every document has been seen or one of them fails to parse.
//
// Before this, nothing in the write path ever parsed a non-markdown artifact's rendered bytes at
// all — a grep of the package finds no yaml.Unmarshal/yaml.NewDecoder anywhere in it outside
// SplitFrontMatter, which parses markdown FRONTMATTER, a different thing pointed at a different
// problem. The output was safe only because renderMetric/spliceRegion happened to be careful;
// that is a renderer's discipline, not an enforced gate, and more renderers are coming
// (filemap, state, versions, urls) that will write into YAML without that same discipline being
// guaranteed, and with no reason to confine themselves to a file's first document either. This
// closes that gap for every document in the stream, in both generate and check mode, the same
// as the markdown half already does.
//
// The failure names both the file (the headline, the same place blameRegion's a.Rel lands) and
// the artifact key (the finding line, "artifacts.<name>", the same shape blameKey's output
// takes) — a gate that fails without naming what to fix is a gate people switch off.
func gateYAML(a Artifact, content string) error {
	dec := yaml.NewDecoder(strings.NewReader(content))
	for {
		var probe any
		err := dec.Decode(&probe)
		if errors.Is(err, io.EOF) {
			return nil
		}
		if err != nil {
			return fmt.Errorf(
				"refusing to write %s — docsgen would be emitting a document that is not valid "+
					"YAML:\n  artifacts.%s: %v [yaml-parse]\n"+
					"fix the renderer or the region's content — a marker-owned artifact writes "+
					"only the region, so a parse failure here is almost always the splice, not "+
					"the surrounding manifest",
				a.Rel, a.Name, err)
		}
	}
}

// blameKey maps a finding back to the config key that produced it, so the error a human reads
// names something they can edit rather than a rule they cannot.
//
// A finding nothing can be blamed on lands on the artifact itself, which is the honest answer:
// "no H1" is a renderer bug, not a config one, and pretending otherwise would send the reader
// to edit YAML that is already correct.
func blameKey(cfg *Config, a Artifact, msg string) string {
	candidates := make([]string, 0, len(a.Spec.Front)+len(cfg.KeyOrder))
	for k := range a.Spec.Front {
		candidates = append(candidates, k)
	}
	candidates = append(candidates, cfg.KeyOrder...)
	candidates = append(candidates, "type", "status", "covers")
	for k := range cfg.BannedKeys {
		candidates = append(candidates, k)
	}
	sort.Strings(candidates)

	for _, k := range candidates {
		if strings.Contains(msg, "`"+k+"`") ||
			strings.HasPrefix(msg, k+" ") || strings.HasPrefix(msg, k+":") {
			return fmt.Sprintf("artifacts.%s.front.%s", a.Name, k)
		}
	}
	if cfg.RequiredFooter != "" && strings.Contains(msg, cfg.RequiredFooter) {
		return "required_footer + artifacts." + a.Name + ".front.tickets"
	}
	return "artifacts." + a.Name
}

// blameRegion is blameKey for a marker-owned artifact, and it deliberately does NOT name a
// config key.
//
// The document's frontmatter, its headings and its footer are the FILE's, written by whoever
// wrote the prose; the artifact contributes one table. Sending that reader to edit
// `artifacts.<name>.front` — a block validateRegion refuses to let them have — would be a
// wrong answer delivered confidently.
func blameRegion(a Artifact) string { return a.Rel }

type GenStatus string

const (
	StatusUnchanged GenStatus = "unchanged"
	StatusWritten   GenStatus = "written"
	StatusCreated   GenStatus = "created"
	StatusDrift     GenStatus = "drift"   // check mode: on-disk content differs
	StatusMissing   GenStatus = "missing" // check mode: never generated
)

type GenResult struct {
	Rel    string
	Status GenStatus
}

// resolveContent produces the exact bytes an artifact's file should hold.
//
// The two ownership models differ ONLY here, and the difference is which bytes get normalised.
//
//   - A whole-file artifact normalises everything it renders, because it wrote everything.
//
//   - A marker-owned artifact normalises ONLY the region body, then splices it between markers
//     in the existing bytes. Running the normaliser over the merged document would be the
//     obvious thing and is wrong: these files are not prettier fixed points — this repo has a
//     611-file formatting backlog — so normalising the whole thing would silently reformat
//     editorial prose the artifact does not own, and the diff would be indistinguishable from a
//     content change. Prose outside the markers must come out byte-identical, which means never
//     touching it.
//
// A marker-owned artifact whose file does not exist is an ERROR, not a creation. There is no
// prose to preserve and no markers to find, so writing the table alone would manufacture a
// document that claims to be a hand-written nav and is not — and the next run would then
// "preserve" the emptiness around it forever.
func resolveContent(ctx *Ctx, a Artifact, old string, absent bool) (string, error) {
	body, err := normalizeMarkdownChecked(a.Render(ctx))
	if err != nil {
		return "", fmt.Errorf("%s: %w", a.Rel, err)
	}
	if a.Region == "" {
		return body, nil
	}
	if absent && a.Spec.Scaffold {
		// Opted in: there is no prose to lose, and the scaffold announces itself.
		return normalizeMarkdownChecked(scaffoldReadme(ctx, a.Spec, a.Region))
	}
	if absent {
		openMarker, closeMarker := regionMarkers(a.Region)
		return "", fmt.Errorf(
			"%s: marker-owned artifact `artifacts.%s` but the file does not exist — docsgen "+
				"writes only the span between\n  %s\n  %s\n"+
				"and will not create the document around them, because a generated file wearing "+
				"a hand-written document's name is exactly what marker ownership exists to avoid. "+
				"Create the file with its prose and both markers first",
			a.Rel, a.Name, openMarker, closeMarker)
	}
	return spliceRegion(a.Rel, old, a.Region, body)
}

// Generate renders every artifact. In check mode nothing is written and any difference is
// reported, which is what makes `docsgen check` usable as a CI gate.
func Generate(ctx *Ctx, check bool) ([]GenResult, error) {
	if err := validateArtifacts(ctx.Cfg); err != nil {
		return nil, err
	}
	if err := validateArtifactScopes(ctx); err != nil {
		return nil, err
	}
	if err := validateNavRows(ctx); err != nil {
		return nil, err
	}
	// AllArtifacts, not Artifacts(ctx.Cfg): the declared set plus one artifact per match of
	// every discoverable family, merged and ownership-checked together. Discovery runs here
	// (rather than earlier, alongside the other validations) because it is validation AND
	// resolution in one pass — a discoverable family with no matches is reported here with the
	// same "config:" shape the other validators use, not a second error shape to recognise.
	artifacts, err := AllArtifacts(ctx)
	if err != nil {
		return nil, err
	}
	// A metric match's claim id comes from a MARKER DISCOVERED IN THE TREE, not from config —
	// there is nothing to check until the corpus has been walked and the claim comments parsed,
	// which is why this cannot live in validateArtifacts and instead runs here, over the
	// resolved set, the same way validateArtifactScopes needs a *Ctx rather than a *Config.
	if err := validateMetricArtifacts(ctx, artifacts); err != nil {
		return nil, err
	}
	var out []GenResult
	for _, a := range artifacts {
		abs := filepath.Join(ctx.Root, a.Rel)

		// Only a genuine not-exist means "never generated". Treating every read failure as
		// absence made a mode-000 but byte-identical artifact report `missing` under check and
		// get REWRITTEN under generate — silently relaxing it to 0644 and breaking invariant 3.
		// A target that is a directory, or one whose parent is unwritable, misreported the same
		// way and then failed later with an error about the wrong thing.
		//
		// The read comes BEFORE the render because a marker-owned artifact's content is the
		// existing file with one span replaced: there is nothing to render into without it.
		old, rerr := os.ReadFile(abs)
		absent := rerr != nil && errors.Is(rerr, fs.ErrNotExist)
		if rerr != nil && !absent {
			return out, fmt.Errorf("%s: reading the existing artifact: %w", a.Rel, rerr)
		}

		content, err := resolveContent(ctx, a, string(old), absent)
		if err != nil {
			return out, err
		}
		// Before the write, and before the comparison check mode makes: an artifact whose bytes
		// the repo's own rules reject is refused in BOTH modes. check writes nothing, so it
		// cannot emit the bad document — but it would otherwise report `unchanged` for a file
		// that is only unchanged because the same rejected bytes are already on disk.
		if err := gate(ctx, a, content); err != nil {
			return out, err
		}

		switch {
		case rerr == nil && string(old) == content:
			out = append(out, GenResult{a.Rel, StatusUnchanged})
		case check && absent:
			out = append(out, GenResult{a.Rel, StatusMissing})
		case check:
			out = append(out, GenResult{a.Rel, StatusDrift})
		default:
			status := StatusWritten
			if absent {
				status = StatusCreated
			}
			if werr := writeAtomic(abs, content); werr != nil {
				return out, fmt.Errorf("%s: %w", a.Rel, werr)
			}
			out = append(out, GenResult{a.Rel, status})
		}
	}
	return out, nil
}

// writeAtomic writes through a temp file in the TARGET directory, then renames. Same directory
// matters: a rename across filesystems is not atomic, so /tmp would silently lose the guarantee.
func writeAtomic(abs, content string) error {
	dir := filepath.Dir(abs)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return err
	}
	tmp, err := os.CreateTemp(dir, ".docsgen-*.tmp")
	if err != nil {
		return err
	}
	name := tmp.Name()
	defer os.Remove(name) // no-op once the rename below succeeds
	if _, err := tmp.WriteString(content); err != nil {
		tmp.Close()
		return err
	}
	// Push the bytes to the device before the name starts pointing at them. This is NOT
	// durability: without also fsyncing the parent directory the rename itself can still be
	// lost to power failure, and claiming otherwise would be worse than not syncing. What it
	// does buy is the failure mode — "the old doc, or the new doc", never "the new name over a
	// zero-length file", which is the one state a regenerable artifact cannot be told apart
	// from a legitimately empty one.
	if err := tmp.Sync(); err != nil {
		tmp.Close()
		return err
	}
	if err := tmp.Close(); err != nil {
		return err
	}
	if err := os.Chmod(name, 0o644); err != nil { // CreateTemp makes 0600
		return err
	}
	return os.Rename(name, abs)
}

// --- normalisation ----------------------------------------------------------------------

var tableLineRe = regexp.MustCompile(`^\s*\|.*\|\s*$`)
var sepCellRe = regexp.MustCompile(`^:?-{1,}:?$`)

// ASCII-only by design: NBSP and the other Unicode spaces are content to prettier, and
// collapsing them would change bytes it intends to keep.
var innerSpaceRe = regexp.MustCompile(`[\t\n\f\r ]+`)

// normalizeMarkdown produces the canonical bytes for a generated file: LF endings, no trailing
// whitespace, exactly one trailing newline, and prettier-formatted tables.
//
// It drops the refusal that normalizeMarkdownChecked reports, because the callers that want
// bytes alone — the layout tests — have nothing to do with it. Generate uses the checked form;
// refusing to write is the only place the distinction buys anything.
func normalizeMarkdown(s string) string {
	out, _ := normalizeMarkdownChecked(s)
	return out
}

// normalizeMarkdownChecked is normalizeMarkdown plus the refusal described on unstableWidth: a
// document holding a cell whose width prettier computes inconsistently is an error, not
// something to render best-effort and hope about.
func normalizeMarkdownChecked(s string) (string, error) {
	s = strings.ReplaceAll(s, "\r\n", "\n")
	lines := strings.Split(s, "\n")
	for i := range lines {
		lines[i] = strings.TrimRight(lines[i], " \t")
	}
	formatted, err := formatTablesChecked(lines)
	if err != nil {
		return "", err
	}
	body := strings.TrimRight(strings.Join(formatted, "\n"), "\n")
	if body == "" {
		// An empty document stays empty. The unconditional `+ "\n"` tail turned "" into "\n",
		// which prettier deletes again on sight — a one-byte file the two tools can never agree
		// on, and the only shape `docsgen check` can report drift on with nothing to show.
		return "", nil
	}
	return body + "\n", nil
}

// fence tracks fenced-code-block state across a line scan. Without it, a markdown table shown
// as an EXAMPLE inside a fence is reformatted as though it were real content. That damage hides
// from a fixed-point test — prettier leaves fences alone, so both sides are individually stable
// — and only a norm(x) vs prettier(x) comparison exposes it. The worst case is a fence inside a
// list item, where the rewrite also flattened the indent and tore the block out of its list.
type fence struct {
	open  bool
	char  byte
	count int
}

// delim reports whether line is a fence delimiter, updating state. Indentation is deliberately
// ignored when detecting one: over-detecting a fence only suppresses table formatting, while
// under-detecting one resumes rewriting code, so the conservative error is the safe one.
func (f *fence) delim(line string) bool {
	t := strings.TrimLeft(line, " \t")
	var c byte
	switch {
	case strings.HasPrefix(t, "```"):
		c = '`'
	case strings.HasPrefix(t, "~~~"):
		c = '~'
	default:
		return false
	}
	n := 0
	for n < len(t) && t[n] == c {
		n++
	}
	if !f.open {
		f.open, f.char, f.count = true, c, n
		return true
	}
	// A closer repeats the OPENER's character at least as many times and carries no info
	// string. Both halves earn their keep: ```` wrapping an inner ``` would otherwise close
	// three lines early, and a ```go line inside a plain fence would close it immediately.
	if c != f.char || n < f.count || strings.TrimRight(t[n:], " \t") != "" {
		return false
	}
	f.open = false
	return true
}

// formatTables rewrites every GFM table in the line slice to prettier's layout. Lines that are
// not part of a table pass through untouched.
func formatTables(lines []string) []string {
	out, _ := formatTablesChecked(lines)
	return out
}

func formatTablesChecked(lines []string) ([]string, error) {
	out := make([]string, 0, len(lines))
	var firstErr error
	var f fence
	for i := 0; i < len(lines); {
		if f.delim(lines[i]) || f.open || !startsTable(lines, i) {
			out = append(out, lines[i])
			i++
			continue
		}
		j := i
		for j < len(lines) && tableLineRe.MatchString(lines[j]) && indentColumns(lines[j]) < 4 {
			j++
		}
		rendered, err := renderTable(lines[i:j])
		if err != nil && firstErr == nil {
			firstErr = err
		}
		// Appended even on error: the caller that discards the error still needs a complete
		// slice back, and every row but the offending cell is correct.
		out = append(out, rendered...)
		i = j
	}
	return out, firstErr
}

// startsTable wants a header row followed by a separator row, neither indented into a code
// block. Four columns of indent IS an indented code block in markdown, so reformatting one
// changes what the reader sees rather than how it is laid out. That rule also declines tables
// nested two list levels deep, which is the price of not having a block parser here.
func startsTable(lines []string, i int) bool {
	return tableLineRe.MatchString(lines[i]) && indentColumns(lines[i]) < 4 &&
		i+1 < len(lines) && isSeparatorRow(lines[i+1]) && indentColumns(lines[i+1]) < 4
}

// indentColumns measures leading whitespace in columns, a tab advancing to the next multiple of
// four, which is how markdown itself decides where an indented code block begins.
func indentColumns(line string) int {
	n := 0
	for _, r := range line {
		switch r {
		case ' ':
			n++
		case '\t':
			n += 4 - n%4
		default:
			return n
		}
	}
	return n
}

func leadingWhitespace(line string) string {
	return line[:len(line)-len(strings.TrimLeft(line, " \t"))]
}

func isSeparatorRow(line string) bool {
	if !tableLineRe.MatchString(line) {
		return false
	}
	cells := splitRow(line)
	if len(cells) == 0 {
		return false
	}
	for _, c := range cells {
		if !sepCellRe.MatchString(strings.TrimSpace(c)) {
			return false
		}
	}
	return true
}

// splitRow splits a table row on unescaped pipes. `\|` inside a cell is content, not a
// delimiter — getting this wrong silently shreds any row containing a pipe.
//
// Runs of whitespace INSIDE a cell collapse to one space because prettier does the same. A tab
// or a double space left standing is both a diff prettier will make and, since it changes the
// cell's measured width, a column width prettier will disagree with on the same pass.
func splitRow(line string) []string {
	s := strings.TrimSpace(line)
	s = strings.TrimSuffix(strings.TrimPrefix(s, "|"), "|")

	var cells []string
	var cur strings.Builder
	escaped := false
	flush := func() {
		cells = append(cells, innerSpaceRe.ReplaceAllString(strings.TrimSpace(cur.String()), " "))
		cur.Reset()
	}
	for _, r := range s {
		switch {
		case escaped:
			cur.WriteRune(r)
			escaped = false
		case r == '\\':
			cur.WriteRune(r)
			escaped = true
		case r == '|':
			flush()
		default:
			cur.WriteRune(r)
		}
	}
	flush()
	return cells
}

type align int

const (
	alignDefault align = iota
	alignLeft
	alignRight
	alignCenter
)

// renderTable lays out one table block. It returns its rows even alongside an error, so a
// caller that only wants bytes still gets a complete document back.
//
// The block's own indent is preserved: tableLineRe accepts a leading indent, so a table nested
// in a list item reaches here, and emitting it at column zero lifts it out of the list item and
// destroys the surrounding document. A block whose rows disagree about their indent is left
// untouched, because there is no single indent that could be correct for all of them.
func renderTable(rows []string) ([]string, error) {
	indent := leadingWhitespace(rows[0])
	for _, r := range rows {
		if leadingWhitespace(r) != indent {
			return append([]string(nil), rows...), nil
		}
	}

	parsed := make([][]string, len(rows))
	width := 0
	for i, r := range rows {
		parsed[i] = splitRow(r)
		if len(parsed[i]) > width {
			width = len(parsed[i])
		}
	}

	aligns := make([]align, width)
	for c, cell := range parsed[1] {
		left := strings.HasPrefix(cell, ":")
		right := strings.HasSuffix(cell, ":")
		switch {
		case left && right:
			aligns[c] = alignCenter
		case left:
			aligns[c] = alignLeft
		case right:
			aligns[c] = alignRight
		}
	}

	// Column width is the widest cell, floored at 3 so the separator row always has room for
	// `---`. Measured in DISPLAY columns, not bytes: prettier measures the same way, and an em
	// dash (3 bytes, 1 column) had this padding to 24 where prettier pads to 22 — after which
	// `task dev:lint:prettier` and `task docs:check` rewrite the file past each other forever.
	widths := make([]int, width)
	for c := range widths {
		widths[c] = 3
		for r := range parsed {
			if r == 1 || c >= len(parsed[r]) {
				continue // the separator is generated, not measured; a short row has no cell here
			}
			if n := displayWidth(parsed[r][c]); n > widths[c] {
				widths[c] = n
			}
		}
	}

	var unstable error
	out := make([]string, 0, len(rows))
	for r := range parsed {
		// A ragged row keeps its OWN cell count. Widening it to the widest row invents header
		// and separator columns nobody wrote; prettier pads such a row to the shared column
		// widths but never grows it a cell.
		cells := make([]string, len(parsed[r]))
		for c := range cells {
			if r == 1 {
				cells[c] = separatorCell(widths[c], aligns[c])
				continue
			}
			if unstable == nil {
				if bad := unstableWidth(parsed[r][c]); bad != 0 {
					unstable = fmt.Errorf(
						"table cell %q contains %U, whose display width prettier computes "+
							"inconsistently; refusing to emit a table prettier would repad on "+
							"every run", parsed[r][c], bad)
				}
			}
			cells[c] = padCell(parsed[r][c], widths[c], aligns[c])
		}
		out = append(out, indent+"| "+strings.Join(cells, " | ")+" |")
	}
	return out, unstable
}

func separatorCell(w int, a align) string {
	switch a {
	case alignLeft:
		return ":" + strings.Repeat("-", w-1)
	case alignRight:
		return strings.Repeat("-", w-1) + ":"
	case alignCenter:
		return ":" + strings.Repeat("-", w-2) + ":"
	}
	return strings.Repeat("-", w)
}

// padCell matches prettier exactly, including that a centred cell sends the odd space RIGHT.
func padCell(s string, w int, a align) string {
	pad := w - displayWidth(s)
	if pad < 0 {
		pad = 0
	}
	switch a {
	case alignRight:
		return strings.Repeat(" ", pad) + s
	case alignCenter:
		l := pad / 2
		return strings.Repeat(" ", l) + s + strings.Repeat(" ", pad-l)
	}
	return s + strings.Repeat(" ", pad)
}

// --- display width ----------------------------------------------------------------------

// unstableWidth returns the first rune in s whose contribution to prettier's width depends on
// the runes around it, or 0 when there is none.
//
// Prettier measures a cell with a grapheme-aware width library, so U+FE0F turns a one-column
// heart into a two-column emoji and a ZWJ collapses five code points into one two-column glyph.
// Matching that needs the emoji sequence tables, and even with them prettier's answer moves as
// those tables are revised. Measured against 3.9.6: a lone ZWJ, ZWNJ, ZWSP or BOM counts ONE
// column there, while the "zero-width means zero columns" model below counts none — so those
// four are refused too, not just the sequences they appear in.
//
// Refusing is the only safe answer. A wrong guess is not cosmetic: it is a file prettier repads
// and docsgen pads back, forever, with two CI gates taking turns failing. A hard error names
// the cell and a human rewrites it; an oscillating artifact has no such exit.
func unstableWidth(s string) rune {
	for _, r := range s {
		if r == 0x200B || r == 0x200C || r == 0x200D || r == 0xFEFF ||
			(r >= 0xFE00 && r <= 0xFE0F) {
			return r
		}
	}
	return 0
}

// displayWidth is the column count prettier lays a string out in: combining marks and
// zero-width code points add nothing, East Asian Wide and Fullwidth characters take two
// columns, everything else takes one. For anything outside ASCII that is not len(), and the
// table layout above is built on the difference.
func displayWidth(s string) int {
	w := 0
	for _, r := range s {
		switch {
		case r == 0x200B, r == 0x200C, r == 0x200D, r == 0xFEFF:
			// Zero width by name. renderTable never reaches this arm — unstableWidth rejects
			// the cell first — but a width function that reported 1 here would be a trap laid
			// for the next caller.
		case unicode.In(r, unicode.Mn, unicode.Me):
			// Combining marks (variation selectors among them) hang off the preceding glyph.
			// This is what makes NFD "e"+U+0301 one column wide rather than two.
		case wide(r):
			w += 2
		default:
			w++
		}
	}
	return w
}

// eastAsianWide is the Wide and Fullwidth ranges of UAX #11, coalesced across the unassigned
// gaps inside CJK blocks — those default to Wide anyway — to keep the table short enough that a
// human can check it. Sorted and non-overlapping, which is what the binary search below needs.
var eastAsianWide = [][2]rune{
	{0x1100, 0x115F}, {0x231A, 0x231B}, {0x2329, 0x232A}, {0x23E9, 0x23EC},
	{0x23F0, 0x23F0}, {0x23F3, 0x23F3}, {0x25FD, 0x25FE}, {0x2614, 0x2615},
	{0x2648, 0x2653}, {0x267F, 0x267F}, {0x2693, 0x2693}, {0x26A1, 0x26A1},
	{0x26AA, 0x26AB}, {0x26BD, 0x26BE}, {0x26C4, 0x26C5}, {0x26CE, 0x26CE},
	{0x26D4, 0x26D4}, {0x26EA, 0x26EA}, {0x26F2, 0x26F3}, {0x26F5, 0x26F5},
	{0x26FA, 0x26FA}, {0x26FD, 0x26FD}, {0x2705, 0x2705}, {0x270A, 0x270B},
	{0x2728, 0x2728}, {0x274C, 0x274C}, {0x274E, 0x274E}, {0x2753, 0x2755},
	{0x2757, 0x2757}, {0x2795, 0x2797}, {0x27B0, 0x27B0}, {0x27BF, 0x27BF},
	{0x2B1B, 0x2B1C}, {0x2B50, 0x2B50}, {0x2B55, 0x2B55}, {0x2E80, 0x303E},
	{0x3041, 0x33FF}, {0x3400, 0x4DBF}, {0x4E00, 0xA4CF}, {0xA960, 0xA97F},
	{0xAC00, 0xD7A3}, {0xF900, 0xFAFF}, {0xFE10, 0xFE19}, {0xFE30, 0xFE52},
	{0xFE54, 0xFE66}, {0xFE68, 0xFE6B}, {0xFF01, 0xFF60}, {0xFFE0, 0xFFE6},
	{0x16FE0, 0x16FE4}, {0x16FF0, 0x16FF1}, {0x17000, 0x187F7},
	{0x18800, 0x18CD5}, {0x18D00, 0x18D08}, {0x1AFF0, 0x1AFFE},
	{0x1B000, 0x1B152}, {0x1B164, 0x1B167}, {0x1B170, 0x1B2FB},
	{0x1F004, 0x1F004}, {0x1F0CF, 0x1F0CF}, {0x1F18E, 0x1F18E},
	{0x1F191, 0x1F19A}, {0x1F200, 0x1F320}, {0x1F32D, 0x1F335},
	{0x1F337, 0x1F37C}, {0x1F37E, 0x1F393}, {0x1F3A0, 0x1F3CA},
	{0x1F3CF, 0x1F3D3}, {0x1F3E0, 0x1F3F0}, {0x1F3F4, 0x1F3F4},
	{0x1F3F8, 0x1F43E}, {0x1F440, 0x1F440}, {0x1F442, 0x1F4FC},
	{0x1F4FF, 0x1F53D}, {0x1F54B, 0x1F54E}, {0x1F550, 0x1F567},
	{0x1F57A, 0x1F57A}, {0x1F595, 0x1F596}, {0x1F5A4, 0x1F5A4},
	{0x1F5FB, 0x1F64F}, {0x1F680, 0x1F6C5}, {0x1F6CC, 0x1F6CC},
	{0x1F6D0, 0x1F6D2}, {0x1F6D5, 0x1F6D7}, {0x1F6DC, 0x1F6DF},
	{0x1F6EB, 0x1F6EC}, {0x1F6F4, 0x1F6FC}, {0x1F7E0, 0x1F7EB},
	{0x1F7F0, 0x1F7F0}, {0x1F90C, 0x1F93A}, {0x1F93C, 0x1F945},
	{0x1F947, 0x1F9FF}, {0x1FA70, 0x1FA7C}, {0x1FA80, 0x1FA89},
	{0x1FA8F, 0x1FAC6}, {0x1FACE, 0x1FADC}, {0x1FADF, 0x1FAE9},
	{0x1FAF0, 0x1FAF8}, {0x20000, 0x2FFFD}, {0x30000, 0x3FFFD},
}

func wide(r rune) bool {
	i := sort.Search(len(eastAsianWide), func(i int) bool { return eastAsianWide[i][1] >= r })
	return i < len(eastAsianWide) && r >= eastAsianWide[i][0]
}
