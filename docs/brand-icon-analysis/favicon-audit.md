# Favicon and logo audit

19 December 2026 · TALOS-mhq2 · Workspace snapshot · Design review only

**[Open Round Three](index.html)** · [Download 40 icon variants](icons.zip) · [Design review](design-review.html) · [Build instructions](README.md)

**[Open Round Two](favicon-round-two.html)** · 68 illustrated mascot concepts for 17 projects. Keep the HTML file beside its three PNG sheets. The [first five](tab-lab-r2-1.png), [next six](tab-lab-r2-2.png) and [final six](tab-lab-r2-3.png) also open directly. Round Two uses its own ballot and browser storage. The 16 px and 32 px previews scale the illustrations directly. Final icons will need hand-tuned small sizes.

**[Open the planning canvas](favicon-canvas.html)** in a browser. If the repository viewer displays the source, open the local file from this checkout. It runs offline. Each row has four original SVG studies, with large previews and light and dark 16 px tabs. The first screen shows the five priority projects. Choose **All 60** for the complete set.

Pick any combination of A through D and write what you would change. **Review & copy picks** creates a brief for chat. **Save notes** exports JSON so a review can move between browsers. Selections stay local until you share them. These are sketches, with shared shapes and palettes where useful. No project artwork was replaced.

[Jump to the round one review, missed surfaces and all 33 decisions](#round-one-design-review).

## Findings

The 57 visible workspace directories yielded 36 primary web surfaces, plus demos, embedded tools and non-web projects. Including hidden scratch work and templates gives **56 browser or preview entries** and **four additional badge groups**. Counts describe entry points, not unique repositories or deployed services.

| Favicon status | Primary | Preview and scratch | Meaning |
|---|---:|---:|---|
| Missing | 18 | 13 | No dedicated icon found in the inspected source |
| Blank | 1 | 1 | Explicit empty data URI |
| Broken | 1 | 1 | Reference has no matching local asset |
| Yes | 5 | 4 | Project icon or icon set found with a reference or framework convention |
| Stock | 5 | 0 | Framework, vendor, emoji or external default |
| Inherited or shared | 3 | 0 | Another app, upstream product or host supplies the identity |
| Local, file or basic | 3 | 0 | Ignored asset, fallback-only file or single-dot placeholder |
| Host | 0 | 1 | A fragment needs the enclosing application to set its tab icon |

**Logo key.** Mark means a recognizable graphic or inline symbol. Type means lettering or a text monogram. Glyph means an emoji or simple indicator. Stock and Shared identify borrowed art. Optional means configuration controls it. None means no dedicated product mark surfaced. Unknown means the content comes from outside the checkout. An existing favicon alone does not establish that a logo appears in the app.

## Five to riff on first

![Four options each for Research Desk, Tor Browser, Portfoliarr, Bibliohazard and Liberator](favicon-priority.png)

A is the recommended starting silhouette, B the monogram, C a second metaphor and D the joke. Mix the results. For example, keep Research Desk A in a tab and put the raccoon on an empty search page.

| Project | A | B | C | D | Art direction |
|---|---|---|---|---|---|
| Research Desk | Paper shell | R | Peer review | Citation bandit | Put the existing terminal prompt on a dog-eared paper. Amber `#ffb544` on `#0a0b0f`. Give the raccoon a footnote in the full logo. |
| Tor Browser | Purple relay | T | Three hops | Incogni-TO | Violet `#ce8bff` onion with two bold contours. Let the ghost peek out of the larger mark. Keep the title explicit so the wrapper is recognizable. |
| Portfoliarr | Closing bell | P | Buy high | Bag holder | Make the stem of the existing p. a candlestick. Mint `#76e1ca` on navy `#0c1724`. Give the bag two deadpan eyes. |
| Bibliohazard | Forbidden reading | B | Page zero | Overdue | An open book with warning horns in acid lime `#c5f55b`. Use a library due-date stamp on the full-size lockup. |
| Liberator | Side B | L | Sound check | Night shift | Blue `#60a5fa` cassette with two reel eyes. Use the same cut corners as Bibliohazard. Put “please rewind” on the larger version. |

### Where the priority identities appear

- **Research Desk** has the inline prompt in `frontend/src/main.tsx` and a separate snapshot header. Keep them visually aligned.
- **Tor** serves a stock pink Selkies bird in the live wrapper. Its HTML references `icon.png` and `icon-512.png` under `/usr/share/selkies/web/`. The dashboard's `tor-browser.png` and the tab icon are independent. Scope any branding to the wrapper.
- **Portfoliarr** already has the `p.` in `frontend/src/features/workspace/WorkspaceChrome.tsx`. Keep the dot visible on the smallest tile.
- **Bibliohazard** still has BookOrbit naming in `client/index.html`. Review the title, Apple title, ICO, PWA source, maskable exports and sidebar together. The Lucide Orbit glyph and `client/src/assets/logo.svg` are separate.
- **Liberator** has two plain HTML entry points. Use one symbol on both. Keep its blue accent distinct from the fork's lime even if the two pages sit next to each other in a tab bar.

## Inventory

Paths start at the workspace root, one level above talos-homelab. The numbers match the canvas. The last column combines the evidence with a proposal.

## Browser apps and consoles

| # | Frontend and source | Tab | Logo | Evidence and recommendation |
|---|---|---|---|---|
| 01 | **Research Desk** · `research-desk/frontend` | Missing | Mark | Inline square prompt in src/main.tsx. Extract the glyph and add a dog-ear. |
| 02 | **Tor Browser** · `talos-homelab/infrastructure/base/vpn-gateway` | Stock | Stock | Live Selkies web/icon.png shows a pink bird. Replace the remote desktop shell icon, including install sizes. |
| 03 | **Portfoliarr** · `portfoliarr/frontend` | Missing | Type | WorkspaceChrome.tsx renders p. as text. Turn the period into a trade indicator. |
| 04 | **Bibliohazard** · `bookorbit/client` | Inherited | Stock | BookOrbit ICO, PWA SVG, touch icon and Lucide Orbit sidebar. src/assets/logo.svg exists separately. Rebrand the whole set. |
| 05 | **Liberator** · `bookorbit/liberator/internal/transport/httpapi/web` | Missing | Type | queue.html and docs.html both use plain headings. Give them one blue cassette mark. |
| 06 | **Hakboard** · `@hakboard-dashboard` | Broken | None | index.html declares SVG but requests absent /favicon.ico. Use a cyan split HK terminal tile. |
| 07 | **Kasa Dashboard** · `@kasa-exporter/kasa_exporter` | Missing | Glyph | `__main__.py` renders a house emoji. Use a plug whose prongs draw a K. |
| 08 | **Gov OS** · `_gov-os/packages/web` | Missing | None | A capitol dome over a command prompt. |
| 09 | **Ahmia / Onion Goblin** · `ahmia` | Yes | Mark | Django context maps images/favicon.ico and the same Onion Goblin logo for both themes. Keep the matching pair. |
| 10 | **Amberdark** · `amberdark/frontend` | Missing | Type | Neon wordmark. Use an amber eclipse with an A-shaped cutout. |
| 11 | **Boomtime** · `boomtime/web` | Yes | Mark | index.html loads favicon.svg. Sidebar.tsx uses boomtime.svg. Keep. |
| 12 | **CatalystBooks (parked)** · `boomtime/web` | Shared | Shared | index.books.html uses Boomtime art. Fold into Bibliohazard. |
| 13 | **AntiScam console** · `catalyst-anticsam-service/src/anticsam` | Missing | Type | console.py and api.py emit HTML. Use a fishhook bent into a question mark. |
| 14 | **Catalyst CLI web UI** · `catalyst-cli/src/internal/web/ui` | Missing | Type | NavMenu.tsx uses a text brand. Put a double chevron inside a keycap. |
| 15 | **Media Explorer** · `catalyst-data/packages/catalyst-data-ui` | Stock | None | index.html uses /viewer/vite.svg. Replace with a broadcast eye. Preserve the /viewer/ base path. |
| 16 | **Gov OS copy** · `catalyst-data/packages/govos/packages/web` | Missing | None | Reuse the Gov OS dome. Keep both source trees in sync. |
| 17 | **Knowledge Graph** · `catalyst-data/packages/knowledge-graph/api` | Missing | None | GraphQL landing page in src/index.ts. Use three linked nodes shaped like a K. |
| 18 | **Catalyst Onion Home** · `catalyst-onion-home/k8s/base/site` | Missing | Type | Static index.html. Use a violet onion sprout inside angle brackets. |
| 19 | **Catalyst Operator** · `catalyst-operator/packages/operator-ui/src/client` | Local | Type | BrandHeader.tsx uses catalyst § operator. PNGs exist locally but `*.png` is ignored. Track the chosen assets and use the orange section sign. |
| 20 | **Catalyst Portfolio** · `catalyst-portfolio` | Yes | None | public/favicon.svg has an amber center. Carry that mark into the masthead. |
| 21 | **Trading Terminal (parked)** · `catalyst-trading-bot/frontend` | Missing | None | No separate artwork planned. |
| 22 | **Catalyst UI gallery** · `catalyst-ui/app` | Stock | None | Uses /vite.svg from the repo public folder. Replace with stacked violet UI panels. |
| 23 | **Dungeon Library** · `dungeon-library` | File | Type | public/favicon.ico is the Vercel triangle. SiteHeader.tsx uses gradient lettering. Explore a crimson rose clasp. |
| 24 | **Factorio Blueprint Calculator** · `factorio-calculator/app` | Yes | Type | Gear and factory PNG family linked in index.html. Reuse the gear in the title. |
| 25 | **FChat Bouncer** · `fchat-bouncer/web` | Yes | None | Three teal message lines in public/favicon.svg. Repeat in the toolbar. |
| 26 | **Gestalt** · `gestalt/frontend` | Missing | None | Use negative space between two profiles to form a G. |
| 27 | **Homepage** · `homepage` | Stock | Optional | src/pages/index.jsx supports overrides. Homelab settings select the external Kubernetes icon. Use a house with a terminal roof. |
| 28 | **Immich Video Faces** · `immich-video-faces/frontend` | Missing | Type | DashboardLayout.tsx uses IVF lettering. Frame a pixel face with cyan crop corners. |
| 29 | **logAIrr** · `logAIrr/web` | Missing | None | Offset three log lines into a tiny skull. |
| 30 | **Notebooks dashboard** · `notebooks/streamlit-app` | Stock | None | app.py sets the chart emoji. Replace with a gridded notebook tab. |
| 31 | **Notion blog** · `notion-cloudflare-blog-worker/src` | Inherited | Unknown | Worker proxies Notion content. Verify served head and use a folded black page with a cursor. |
| 32 | **ProtonVPN panel** · `protonvpn-cert-manager/internal/panel` | Blank | None | render.go and docs.go opt out with data:,. Use a tunnel ring with a keyhole. |
| 33 | **Pytillery** · `pytillery/web` | Missing | Type | ConsoleShell.tsx uses text. Use a parabolic trajectory ending in a starburst. Rebuild the embedded UI. |
| 34 | **Scene Engine** · `scene-engine/frontend` | Missing | Mark | main.tsx has opposing arrows in inline SVG. Export that mark. |
| 35 | **Scene Engine private copy** · `talos-private/base/scene-engine/frontend` | Missing | Mark | Keep the same arrow icon as the standalone source if this copy still ships. |
| 36 | **System Graph** · `system-graph/frontend` | Basic | Mark | Inline purple dot in index.html. AppShell.tsx has a multi-dot glyph. Connect three dots to make it distinctive. |

## Previews, decks and scratch apps

| # | Frontend and source | Tab | Logo | Evidence and recommendation |
|---|---|---|---|---|
| 37 | **README preview** · `@TheBranchDriftCatalyst/.preview` | Missing | None | server.js mentions favicon in a comment. Add a Markdown chevron. |
| 38 | **Release demo** · `@git-repo-template/.catalyst/demo` | Missing | None | A tiny package with a pull tab. Give new projects an override. |
| 39 | **Document renderer** · `catalyst-agentic-docx/internal/htmlrender` | Blank | None | html.go emits data:,. Offer an opt-in inline page glyph for standalone HTML. |
| 40 | **Example app** · `catalyst-images/example-app/src` | Missing | None | Inline a shipping crate in index.js. |
| 41 | **Theme preview** · `catalyst-themepark/preview` | Missing | Type | Use a striped paint roller for the preview only. |
| 42 | **Gestalt demo** · `gestalt/.catalyst/demo` | Missing | None | Reuse the Gestalt G. |
| 43 | **Pytillery pitch** · `pytillery/docs/pitch` | Missing | None | Use the Pytillery trajectory in the Slidev deck. |
| 44 | **Slidev kitchen sink** · `slidev-example/decks/kitchen-sink` | Yes | Mark | slides.md sets /favicon.svg. Theme includes CatalystLogo.vue. |
| 45 | **Alivia’s Magical Travels** · `.scratch/alivias-travels` | Yes | None | Keep public/favicon.svg and reuse it in the header. |
| 46 | **BT Radar** · `.scratch/bt-radar/internal/web/static` | Yes | Glyph | Inline green radar rings. Reuse them beside the heading. |
| 47 | **Watermark** · `.scratch/catalyst-watermark/web` | Missing | None | A fingerprint inside a droplet. |
| 48 | **EPUB Audiodrama** · `.scratch/epub-audiodrama/frontend` | Yes | Mark | Next app/icon.svg and public/favicon.svg contain an orange monogram. Keep one master. |
| 49 | **IoT dashboard** · `.scratch/esp32-iot-swarm/catalyst-iot-controller/app/web_interface` | Missing | None | Chip with two antenna ticks. |
| 50 | **gRPC web chat** · `.scratch/grpc-docker-example/web-client` | Missing | None | Pair of interlocking speech bubbles. |
| 51 | **Image Sorter** · `.scratch/image-sorter/web` | Missing | None | Offset photo frames with a checkmark. |
| 52 | **N-Queens** · `.scratch/n-queens` | Host | None | Route fragment. Set a crown icon in the parent app if embedded. |
| 53 | **Van control** · `.scratch/rtos-van-controll/firmware/main/www` | Missing | None | A two-window pixel van for both HTML pages. |
| 54 | **Secure Coms** · `.scratch/secure-coms/web` | Missing | None | Speech bubble with a sealed flap. |
| 55 | **Who’s Winning Now** · `.scratch/whoswinningnow/frontend` | Broken | None | Requests /vite.svg without a matching public asset. Use a split scoreboard. |
| 56 | **Slidev deck starter** · `slidev-example/decks/_template` | Missing | Mark | The theme supplies CatalystLogo. Set a default favicon in the starter frontmatter. |

## Native and embedded surfaces

| # | Frontend and source | Tab | Logo | Evidence and recommendation |
|---|---|---|---|---|
| 57 | **Swiss Army Knife** · `@catalyst-swiss-army-knife` | Native | Mark | manifest.json maps three extension sizes to public/icons/catalyst.png. Use purpose-sized exports. |
| 58 | **PR Widget / PArr** · `pr-widget` | Native | Mark | PRWidget/Resources/Assets.xcassets has app icon sets. Treat samples as menu bar ideas. |
| 59 | **Dev Overlay** · `dev-overlay/web` | Host | None | Injected UI. Use a tool badge and leave the host tab alone. |
| 60 | **Operator panels** · `catalyst-operator/packages` | Host | Shared | Memory, Engine, Images, Tickets, Workspace and Knowledge clients share Operator’s shell. Use small module badges. |

## Other workspace entries

The following directories were included in the scan. They have no separate first-party browser tab to brand in this snapshot, or are already represented above.

| Scope | Disposition |
|---|---|
| `@openscad`, `_voicemod`, `catalyst-agentic-sdlc`, `catalyst-llm`, `catalyst-rum`, `catalyst-swift`, `claude-silo`, `gpu-broker`, `morphing`, `pentest`, `secondlife-scripts`, `wtf-congress` | Tooling, libraries, service code, fragments or empty folders. No independent web entry surfaced. |
| `mac-sdlc-node` | Bundled third-party UI and test comparison pages. No separate product tab assigned. |
| `talos-homelab-vpn-graph`, `talos-homelab-vpn-pin` | Alternate worktrees. Keep branding decisions in the main checkout. |
| `talos-homelab`, `talos-private` | Host deployments and external images. The named Tor wrapper and local Scene Engine copy are included. External images do not each count as a workspace frontend. |
| `.scratch/catalyst-kgb`, `.scratch/conan-mod`, `.scratch/gestalt`, `.scratch/langgraph-dev`, `.scratch/sqlite-postgresql`, `.scratch/supreme-disco`, `.scratch/taproot-devtools` | No additional independent UI identified. |
| `Tiltfile`, `~`, `.claude`, `.vscode`, `.DS_Store` | Workspace and tool metadata. |

## Round one design review

The saved review covers 33 of the 60 rows. **15 picks, 16 requests for a rethink and two projects to park.** Of the 15 picks, 11 were A, three were C and one was B. No D was selected. Factorio and Pytillery had both a pick and a request for more personality. The other 27 rows are unreviewed. Their absence is not a vote. Row IDs below use the canvas numbering, one greater than the JSON keys.

### What the existing artwork gets right

The strongest reference is Onion Goblin. The onion bulb forms the goblin’s head, the sprout identifies the onion and the expression sells the joke. The original canvas separated the subject and the gag into different columns. Keep the useful silhouette and give that object a personality of its own.

| Reference in the workspace | What survives at tab size | What to borrow |
|---|---|---|
| `ahmia/site/onion_goblin/static/images/{favicon.ico,onion-goblin.svg}` | A green face, pointed ears and purple onion cap | Use a mascot close-up for the tab. Keep the name in the complete lockup. The context processor points both logo variants at Onion Goblin. |
| `factorio-calculator/app/public/favicon-x-*.png` | The sunset survives better than the smokestacks | The existing 16, 32, 64, 128 and 192 px family is real. Preserve the large art. Draw the tiny version with fewer teeth, one stack and a wider gap around the factory. |
| `boomtime/web/public/favicon.svg` | A red clock arc and a terminal prompt | Let a familiar piece of hardware do two jobs. Keep the animation optional. The watch companion uses its own raster version. |
| `pr-widget/PRWidget/Resources/Assets.xcassets` | The hat and skull can stand alone | PArr makes a pirate pun into a whole world. Use this approach for mascots and keep the treasure, lettering and scenery for the header. |
| `@catalyst-swiss-army-knife/public/icons/catalyst.png` and `slidev-example/decks/kitchen-sink/public/favicon.svg` | Pink and cyan edges read against nearly black ground | Reuse the lighting. Let each project have its own outline. |
| `bookorbit/client/public/pwa-icon-source.svg` and `client/src/assets/logo.svg` | Orbit is a thin ring. The file named logo.svg is the Vue mark. | Neither is a Bibliohazard identity. Design a library warning sign from scratch. |
| `dungeon-library/public/favicon.ico` | Vercel triangle with low contrast on dark surfaces | This is placeholder art. Try a rose clasp on an oxblood book. |
| `catalyst-operator/packages/operator-ui/src/client/public/favicon.png` | A circuit hexagon enclosing M | The local file is Git-ignored and the letter is ambiguous. Confirm the intended brand before tracking it. |
| `fchat-bouncer/web/public/favicon.svg` and `catalyst-portfolio/public/favicon.svg` | Three teal lines and a warm reticle respectively | Keep calm utility marks where they work. Spend the illustration budget on the projects that need it. |

### Coverage corrections

The original 60 IDs remain stable for loading earlier ballots. These additional deployment and companion surfaces are outside that denominator.

| Additional surface | Evidence | Decision |
|---|---|---|
| Catalyst sign-in | [Brand assets](../../infrastructure/base/authentik/catalyst-brand-assets-configmap.yaml) embed a chevron-and-dot favicon and a hexagon wordmark as encoded SVGs. | Keep. Use this palette as a family reference. |
| Private sign-in | `talos-private/authentik-brand-talos-private/brand-assets-configmap.yaml` supplies a magenta T and a typewriter wordmark. | Keep separate from the main identity. |
| Secure Chrome | A live file comparison found identical Selkies `web/icon.png` bytes in Secure Chrome and Tor Browser. | Split these two first. A chrome helmet and a disguised onion should never be confused. |
| Eight Homepage variants | [Overlay settings](../../applications/homepage/overlays) for apps, arrs, data, home, infra, llm, master and obs all select the Kubernetes PNG. | Use the selected H throughout. Distinguish apps with a grid, arrs with a reel, data with a stack, home with a roof, infra with a rack, llm with a spark, master with a crown and obs with a pulse. |
| Boomtime companion icons | `boomtime/extensions/boomtime-watch` contains phone and watch icon sets. `boomtime/extensions/vscode-wakatime/package.json` selects WakaTime art. | Include both in a cross-platform review. Preserve upstream branding where required. |
| Deployment-only UIs | Godseye, Haven, OpenCharts and OpenGym have local ingress declarations. The sibling source scan established no dedicated icon ownership for them. | Separate live host checks from authored frontend work. A dashboard shortcut or a permitted favicon route does not establish which artwork the browser receives. |

### Decision log and proposed riffs

The selected letter refers to the original board. The design proposals below interpret the review. They do not change or approve production assets. Parked rows stay in the original canvas for compatibility.

| Canvas row | Pick | Next design direction |
|---|---|---|
| 01 · Research Desk | Rethink | **The peer-review goblin** · A suspicious little archivist peers through a loupe so big it replaces one eye. The lens reflection is a terminal prompt. At 16 px, keep one giant eye, one furrowed brow and a paper ear. Save the red string and corkboard for the header. |
| 02 · Tor Browser | Rethink | **Three onions in a trench coat** · The top onion has a turned-up collar and two guilty eyes. The other two become the lapels. Lose the body in the tab. A hat, eyes and a purple onion point should still read as a very bad disguise. |
| 03 · Portfoliarr | Rethink | **Diamond hands, portfolio on fire** · A mint diamond squeezed by two pixel fists. In the full badge the chart behind it falls straight off a cliff. The tiny version keeps the diamond and blocky knuckles. Retire the p. as the main silhouette. |
| 04 · Bibliohazard | Rethink | **Unattended books may bite** · A public-library sign crossed with a hazard placard. A fluorescent warning triangle holds a book whose open pages are jaws. In the full sign, a library card sticks out like a tongue. Keep the book and the triangle legible first. |
| 05 · Liberator | Rethink | **Side B ate the tape** · A battered cassette with one wild reel eye, one blinking LED and a tape loop that curls into a devil tail. On the big mark, the tape spells an L. The two little teeth should match the Bibliohazard book. |
| 12 · CatalystBooks | Park | **Fold into Bibliohazard** · Retire the separate art direction. Keep this row as a historical pointer while the Books entry still exists. |
| 13 · AntiScam console | C | **Keep C · Spam guard** · Preserve the shield and check. One deliberately crooked tick gives it attitude without making a security indicator hard to read. |
| 14 · Catalyst CLI web UI | Rethink | **The command prompt bites back** · Turn the Catalyst chevron into the jaws of a tiny terminal gremlin. The cursor is its last tooth. In the full lockup let it chew a cable. |
| 15 · Media Explorer | Rethink | **Pirate television** · A CRT with a single bloodshot eye, bent antenna and a color-bar grin. The 16 px version is an eye inside a convex monitor. |
| 16 · Gov OS copy | Rethink | **Moloch at the hearing** · Give the capitol dome bull horns. Columns become clenched teeth and the front stairs a stamped ballot. Reuse for Gov OS #08 if both trees share the identity. |
| 17 · Knowledge Graph | A | **Keep A · Connect facts** · Keep the three-node graph. Put the orbit glow on the selected node at header size. |
| 18 · Catalyst Onion Home | Rethink | **An actual onion house** · The bulb is the house. A shoot bends into a chimney, the layers form an arch and one warm doorway glows at the base. The doorway survives at 16 px. |
| 19 · Catalyst Operator | Rethink | **The operator is an octopus** · Keep the existing circuit hexagon. A sleep-deprived octopus runs six consoles inside it. At tab size show a pair of eyes and two tentacles reaching out of the frame. |
| 20 · Catalyst Portfolio | Rethink | **Portfolio under observation** · Keep the amber sun and reticle. Give the sun a slit pupil and a single pixel of reflected code. The larger version can watch the cursor. |
| 21 · Trading Terminal | Park | **Park this project** · Drop the trading terminal from the active art queue. This is a design decision only. |
| 23 · Dungeon Library | Rethink | **Gothic romance** · Blackletter D formed by two crimson book covers. A thorned magenta rose doubles as the clasp. Let the rose silhouette read alone at 16 px. |
| 24 · Factorio Blueprint Calculator | C | **Keep the factory, make it hungry** · You already have the gear, pink sunset and black factory. Keep C’s factory inside that gear. Use two furious furnace windows and a smoke plume shaped like a question mark. Redraw the tiny cut with six broad teeth and one chimney. |
| 25 · FChat Bouncer | A | **Keep A · Night messages** · Keep three cyan strokes and the speech bubble. The short middle line already does the work. |
| 26 · Gestalt | C | **Keep C · Overlap** · Keep two intersecting circles. A tiny face can appear in the shared space at 48 px, while the tab keeps the circles. |
| 27 · Homepage | B | **Keep B · H monogram** · Keep the H across the eight dashboard tabs. Vary its right leg with a simple section shape and a contrasting accent. |
| 28 · Immich Video Faces | A | **Keep A · Crop frame** · Keep the cyan frame corners. Let the face mug for the camera only on larger surfaces. |
| 29 · logAIrr | A | **Keep A · Fatal error** · A skull made of log lines works because the joke is about the product. Keep the lower jaw and three unmistakable lines. |
| 30 · Notebooks dashboard | A | **Keep A · Plot twist** · Keep the spiral notebook silhouette and rising plot. Use a chunkier line at 16 px. |
| 31 · Notion blog | Rethink | **The haunted margin** · A dog-eared zine with two eyes peeking out from behind a heavy redaction bar. Use one ink block and a page fold in the tab. |
| 32 · ProtonVPN panel | Rethink | **Totally unclassified** · A phosphor-green terminal seal. A cursor blinks inside a watcher’s eye and a document stamp reads TOTALLY UNCLASSIFIED. No microtext in the tab. |
| 33 · Pytillery | A | **Keep A · Missed the target** · Bend the trajectory into a ridiculous ricochet that hits the test rig. At 16 px keep the single arc and impact star. |
| 34 · Scene Engine | Rethink | **A clapperboard with horsepower** · A film clapper is the cylinder head on a V-twin engine. The stripes become cooling fins. Keep one stripe and one piston for the tab. |
| 35 · Scene Engine private copy | Rethink | **Use the same Scene Engine mark** · One shared design for both source trees. Avoid an accidental second identity. |
| 36 · System Graph | A | **Keep A · Mesh** · Preserve the connected nodes. A bright hub and dark satellites distinguish this from Knowledge Graph. |
| 44 · Slidev kitchen sink | A | **Keep A · Next slide** · Keep the slide frame and triangular play cutout. Borrow the cyan-to-magenta edge from the existing hexagon. |
| 46 · BT Radar | A | **Keep A · Ping** · The live idea is already there in the source radar rings. Add one unusually bright blip to the sweep. |
| 47 · Watermark | A | **Keep A · Provenance** · Keep the drop. A fingerprint ridge can sit inside at larger sizes. |
| 59 · Dev Overlay | A | **Keep A · Inspect** · Use the brackets as an overlay badge. Leave the host page’s icon alone. |

### Round two comparison

The second board covers the 16 rethink rows plus Factorio and Pytillery. Both Scene Engine rows share one design set. IDs retain the original numbering. Bibliohazard compares a warning placard, a book biting a library card, a biohazard symbol growing out of a book and a skull wearing a book. Skip the automatic letter option. Compare the four at 16 px in monochrome first. Each survivor gets a small hand-tuned tab mark, a larger colored app icon and a full illustrated lockup. Let the full logo carry the secondary jokes.

## Design and rollout plan

1. **Choose the five priority silhouettes.** Compare at 16 px before choosing a large logo. Use different outlines and preserve the joke in the full artwork if it makes the small version noisy.
2. **Fix fragile references.** Start with Hakboard, Operator, both Vite placeholders and the missing scratch asset. Check that a clean checkout contains each file. For explicit blank icons, confirm the preview or document should own the tab.
3. **Reuse existing marks.** Start with Scene Engine, System Graph, Factorio and BT Radar. Keep both Gov OS trees and both Scene Engine copies aligned. Reserve the project-specific versions for the primary tools.
4. **Cover the long tail.** Add portable defaults to previews and templates. Use the parent project icon for secondary docs and demos. Embedded panels and extensions get badges only.
5. **Verify before rollout.** Check SVG and fallbacks against the actual deployment base path. Inspect the response MIME type to catch HTML fallback pages, refresh browser and PWA caches, compare a clean build in dark and light tabs, and verify that app, touch, install and dashboard art agree. Avoid text, fine gradients and outlines thinner than one device pixel at 16 px.

## Audit boundary

The review combined local entry files, package manifests, rendered HTML in server source, static assets, framework conventions, inline SVGs, header components, Git tracking and the running Tor wrapper. Dependency directories, vendored apps, generated bundles, test reports and duplicate worktrees were excluded as independent products. The local checkout may differ from a deployed build. Except for the Tor and Secure Chrome spot checks, these are source findings, not a live crawl of every hostname. An injected runtime icon, reverse proxy or untracked local asset can change what a browser actually displays.
