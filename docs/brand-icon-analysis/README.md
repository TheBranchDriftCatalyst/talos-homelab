# Tab Lab

[Open the board](index.html) · [Icon pack](icons.zip) · [Workspace audit](favicon-audit.md)

Open index.html in a browser with the folder intact. For a local HTTP preview, run this from the repository root and visit [Tab Lab](http://127.0.0.1:8473/).

```sh
python3 -m http.server 8473 --bind 127.0.0.1 --directory docs/brand-icon-analysis
```

## Review an icon

Compare the original illustration with the enlarged 16 px grid. Check the light and dark tabs for contrast. Use **Tabs only** to spot lookalikes. Select multiple finalists if needed, add notes and use **Save notes** to export a Round Three ballot. **Load notes** restores it. Browser drafts are local to the current origin.

The 14 Round Two picks each have two new variants. A preserves more detail and B uses larger blocks. The original letter appears beside the illustration. Research Desk, Tor Browser and Catalyst Portfolio still have four distinct options each. Match the project number and **Round Three** letter to a folder in the ZIP.

## Edit and rebuild

Edit the palette and project grids in [pixel-studies.js](pixel-studies.js). Keep IDs stable for saved ballots. Each row uses one character per pixel and a dot for transparency. An 8 × 8 grid doubles to 16 × 16. The board and exporter share the same renderer. Use a new ballot version in board.js when changing the meaning of choices.

With Node.js 22 and zip installed, run these commands from the repository root.

```sh
node docs/brand-icon-analysis/build.cjs
unzip -tq docs/brand-icon-analysis/icons.zip
```

Each variant includes a transparent 16 px PNG, a nearest-neighbor 32 px PNG and an ICO containing both sizes. These are review assets. Building them leaves application repositories unchanged.

## Earlier rounds

[Round One](favicon-canvas.html) covers the initial concepts. The [art review](design-review.html) records feedback on 33 rows and omits the private reference gallery. [Round Two](favicon-round-two.html) explores 68 mascot illustrations. Keep the three PNG sheets beside the HTML files.
