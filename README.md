# Coffee Lab

Separate mirror project of the Flavor Lab: coffee deserves its own graph, not
a corner of the food graph. Dimensions are **bean × roast × extraction**.

## Scope

See `coffee-project-scope-2026-12-06.md` for the full scope.

- **Bean**: species (Arabica / Robusta) and regional varieties / processing
  styles. FlavorDB bean coverage is thin (Arabica: 11 molecules), so bean
  profiles come primarily from published GC-MS papers.
- **Roast**: four levels (light → dark), tracked from papers — roast does not
  exist as a FlavorDB dimension.
- **Extraction**: espresso, pour-over, French press, cold brew (and more) —
  papers measure the cup, bean papers measure grounds; the two frames are
  tagged `bean` vs `cup` and never silently merged.
- **Blend model**: percentage-weighted bean profiles × intensity (OAV) =
  predicted intensity per note. Your palate calibrates it. Inspired by
  Philz-style proprietary house blends: the model predicts how ratios
  amplify or mute each flavor note, not just which notes are present.
  The same percentage model is piloted on food recipes in the Flavor Lab
  (`recipe-percentage-pilot-2026-12-06.md`, included here as the shared
  reference).

## Status

Scoping complete (2026-12-06). Build not yet started — the scope doc is the
approved design; the engine, roast ladder, extraction ladder, and
Arabica-vs-Robusta tests are next.

## Related

- [Flavor Lab](https://github.com/ezhou89/flavor-lab) — the parent project:
  deterministic FlavorDB pairing engine, two-way deliciousness/nutrition
  scoring, chef-breakdown pipeline. Coffee Lab reuses its grounding rules:
  deterministic computation only, every molecule traced to a source, gaps
  flagged, estimates labelled, no hallucinated combos.
