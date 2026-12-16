# Ahmia content filter terms

`ahmia-site`'s `settings.py` opens these eight files **at import time** and builds the
term list that filters search results. All eight categories are CSAM-related. The app
cannot start without the files, and it will serve unfiltered `.onion` search results if
the files exist but are empty.

## Why these are empty here

Upstream ships only a 56-byte `banned_terms.map` example. The eight real lists are
**not published** by the Ahmia project, and publishing a CSAM-term list would itself be
harmful, so there is nothing to vendor.

## The two gates that stop an accidental unfiltered deploy

1. The **image ships no map files at all** (`image-site/Dockerfile` creates them empty
   for `collectstatic`, then deletes them). A missing mount is a hard import failure.
2. `run-site.sh` counts real terms with the same pattern `read_filter_terms` uses and
   **refuses to start at zero**, because Django imports empty maps without complaint and
   the result looks perfectly healthy from outside.

Running deliberately unfiltered requires setting `AHMIA_ALLOW_EMPTY_FILTERS=yes` on the
Deployment — a loud, single-purpose, auditable switch.

## Format

nginx map syntax; only lines matching `"~*<term>" 1;` are read. Anything else, including
`#` comments, is ignored by the parser.

```
"~*some term" 1;
"~*another[0-9]+pattern" 1;
```

## To populate

Obtain the category lists from the Ahmia project directly, or substitute an equivalent
vetted blocklist, and replace each file. The `configMapGenerator` in
`../kustomization.yaml` picks up the contents and rolls the Deployment.
