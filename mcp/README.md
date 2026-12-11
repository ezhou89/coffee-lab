# Coffee MCP server (standalone)

The Coffee Lab matrix over MCP — coffee tools only, no flavor-graph
bundle needed. Data comes from `coffee_matrix.json` (the verified
build output), bundled into the package as package data — an install
carries its own copy, so no checkout and no environment variables
are needed.

## Tools

| Tool | What it returns |
|---|---|
| `coffee_matrix()` | 48-cell overview: derived vs gap |
| `coffee_roast_ladder()` | Odor intensity per roast level |
| `coffee_extraction_ladder()` | Concentration/TDS/pH per method |
| `coffee_species_contrast()` | Arabica vs Robusta markers |
| `coffee_mocha_pairing()` | Coffee∩Cocoa 125 + context pairs (from the matrix file) |
| `coffee_chocolate_brew(brewer, roast, baseline, brew_method)` | A sourced tasting comparison for medium-roast automatic drip, or a request for missing details or a scope limit |
| `coffee_brew_recommendation(bag_name, flavor_goal, brewer, roast, baseline, brew_method)` | Public bag identity, source-linked facts, and one tasting comparison |
| `coffee_brew_experiment(request, subject_name, reference_name)` | A controlled comparison for distinct flavor goals, preservation constraints and reference coffees |

### Design a tasting experiment

Call `coffee_brew_experiment` with the actual brewer, whether the cup is
already brewed, and which flavors you want to change or keep. Include public
product names if relevant. Put the subject and reference names in their
optional separate fields when you know their exact labels.

```json
{"request": "I've brewed a black V60. I'd like more floral and citrus character without losing cocoa. I can split this cup."}
```

The response gives a first comparison, what to hold fixed, what to score
separately and what to do next. A published tasting note describes a source's
coffee. Your comparison evaluates your cup. Unknown identity or a different
brew method can limit which research applies. The route uses the existing
optional official-catalog lookup and leaves the comparison in your hands.

### Named bag recommendation

Pass the roaster and name printed on the bag plus the flavor goal. The tool
tries the reviewed registry first. If the bag is unresolved, it can inspect
a bounded set of official catalog pages. Catalog requests use fixed public
URLs without any request fields. The response distinguishes a reviewed
match, a live listing, an ambiguous identity, or an unverified bag. Live
listing facts describe the catalog. A user’s bag can differ.

The response contains one comparison, its study scope, and any question
needed to choose brew settings. A bag lookup can fail offline, outside
the catalog scope, or when available listings do not establish identity.
Set `COFFEE_OFFICIAL_LOOKUP=off` to use the reviewed registry only. Requests
are not recorded. The HTTP guard keeps its transient rate buckets in memory
and excludes addresses and request URLs from its logs.

### Pike Place example

For “How do I make Starbucks Pike Place more chocolatey?”, pass
`{"bag_name":"Starbucks Pike Place","flavor_goal":"more chocolatey"}` to
`coffee_brew_recommendation`. If you already have a black cup, the tool
suggests splitting it and slightly diluting one sample. The response keeps
the unconfirmed format and family-level context separate from the exact
café, ground and whole-bean listings. The drip papers motivate a comparison.
They did not test Pike Place or this post-brew dilution.

### Chocolate-note example

[Peet's lists Big Bang](https://www.peets.com/products/big-bang) as a medium roast
with a milk-chocolate note. For that bag in a
[Moccamaster KBGV Select drip brewer](https://us.moccamaster.com/collections/automatic-drip-stop-coffee-brewers),
call `coffee_chocolate_brew` with
`{"brew_method":"automatic_drip","roast":"medium roast"}`. The client maps
the selected method to `automatic_drip`, `full_immersion`, `espresso`, or
`other` and supplies the roast stated on the bag. For example, French press
maps to `full_immersion` and manual pour-over maps to `other`. The client can
keep the model name for display, or pass a recognized model as optional
`brewer` context. Older calls that pass `brewer` without `brew_method` still
accept known labels such as `drip coffee (Moccamaster KBGV Select)`.

Leave unknown inputs empty so the tool can ask for them. The tool does not
infer roast from a bag name. Pass `baseline` only if the drinker has described
their cup.

The tool returns a small side-by-side dilution with two study records. A
trained panel rated dark-chocolate intensity in one medium-roast drip coffee.
In a separate consumer study, the dark-chocolate checkbox was selected more
often at higher target strength. The checkbox records whether a note was
reported. Overall liking was scored separately.

Taste the two cups side by side to compare whether cocoa is noticeable, how
intense it seems, and which cup you prefer. Neither study tested Big Bang,
the roaster’s milk-chocolate descriptor, or post-brew dilution. [Trained-panel
study](https://doi.org/10.1111/1750-3841.15326) · [Consumer data and
provenance](https://doi.org/10.25338/B8993H) · [Aggregate condition
table](../paper-data/dryad-chocolate.json).

## Install

```bash
uvx --from "coffee-mcp @ git+https://github.com/ezhou89/coffee-lab#subdirectory=mcp" coffee-mcp
```

That command works as-is — no checkout, no environment variables.
The matrix data is bundled into the package (see above).

Client configs: `clients/` (Claude Desktop, Claude Code, Cursor,
VS Code — same shapes as flavor-lab's `mcp-server/clients/`).

From a checkout:

```bash
cd mcp
uv sync
uv run coffee-mcp
```

(`uv sync` installs exactly the committed `uv.lock`. The SDK pin
lives in `pyproject.toml`.)

### Data resolution (override only)

The server loads its matrix in this order:

1. `COFFEE_MATRIX_PATH`, when set — an explicit override, e.g. the
   Docker image points it at the repo-root build output.
2. The copy bundled inside the installed package (the normal case).
3. A `coffee_matrix.json` in a parent directory (running from a
   coffee-lab checkout).

You only need `COFFEE_MATRIX_PATH` if you deliberately want the
server to read a different matrix file than the one it shipped with.

## Full server

For flavor pairing, breakdowns, gaps, and live coffee-pairing
computation against the whole graph, use the full server in
[flavor-lab/mcp-server](https://github.com/ezhou89/flavor-lab/tree/main/mcp-server)
— it includes these same coffee tools plus the flavor graph.

## Honesty note

No matrix cell is directly measured — no paper measures a species ×
roast × method combination. "Derived" cells join bean-frame roast data
with cup-frame extraction data; all 24 Robusta cells are gaps. See
`coffee-matrix-build-2026-12-06.md`.

## Licenses

Code here: MIT (see `../LICENSE` — same terms as flavor-lab's
mcp-server). Data: papers cited in the matrix file retain their own
licenses; FlavorDB data is CC BY-NC-SA 3.0 (research use, not
commercial).

### Ask for more of a note in the bag you have

Use `coffee_brew_experiment` with a normal question, for example: “How can I
get more chocolate taste from Pike Place Roast Ground in my drip machine
without making it more bitter?” The reply keeps the coffee fixed and scores
cocoa and bitterness separately. A trial based on a similar study is labeled
as a transfer, not a finding for that bag. A note being easier to detect isn't
the same as an increase in its intensity.

Finding another bag and blending start from different questions; the MCP
doesn't convert those requests to brew changes. If “less acidic” could mean
taste or a chemical measure, the tool asks which. For an explicit pH request
it won't substitute tasting. When nothing fits the question and setup, the
reply may say `insufficient_evidence` with no trial. The compatibility
`coffee_brew_recommendation` tool uses the same selection policy.
