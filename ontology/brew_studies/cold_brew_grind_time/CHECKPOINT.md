# Cold brew grind and contact time

The replayable JSON imports [Córdoba et al. (2019)](https://doi.org/10.1038/s41598-019-44886-w), Tables 1–3, under the article's CC BY 4.0 license. All 10 treatment IDs resolve across 50 physicochemical values, 60 panel quality scores and 260 descriptive panel intensities. Displayed confidence intervals and comparison group letters stay with each value. The strongest join is the same preparation condition. There are no per-cup assay keys. Figure 3's relative headspace signals were measured only for the two selected coarse, 14-hour cold treatments and remain linked.

## A disagreement that changes the trial

In the published Batali experiment, 4°C and 92°C immersion arms were served at the same 4°C and targeted the same strength. The cold arm generally scored lower for bitterness. In Córdoba's Nariño coarse 14-hour arm, the cold coffee's bitterness score was 2.17 versus 2.00 for the hot comparator, and the values share the letter `a`. That numeric reversal does not establish a statistically different direction. Their methods changed preparation, final strength, service temperature (19°C versus 70°C) and tasting session. Scores from that contrast cannot determine the effect of brew-water temperature alone.

The cocoa endpoints can also move in different directions. The same Nariño comparison produced cocoa aroma means of 1.33 cold and 0.83 hot, but cocoa taste means of 1.83 cold and 2.50 hot. Dark chocolate taste and bitter aftertaste are their own observations. None is a binary detection score or a consumer preference rating.

**Previous shortcut:** “Try the stronger cold brew or steep longer for more of the flavor you like.”

**Evidence-backed test:** For a given coffee, compare coarse-grind 14-hour and longer room-temperature immersion using the same water, filtration and serving temperature. The longer 22-hour arms yielded higher TDS for both coffees, but coarse 14-hour received the highest overall-impact panel score among cold treatments for both. Score strength, target aroma and taste, and personal liking separately. The 14-hour option is a practical comparator from this study, not a universal optimum.

## Replay

```sh
proof=$(mktemp -d)
python -B build_grind_time_evidence.py --output "$proof/cordoba.json"
cmp cordoba-2019-cold-brew-grind-time.json "$proof/cordoba.json"
```

[Batali 2022 controlled immersion trial](https://doi.org/10.3390/foods11162440) · [Córdoba 2019 article and figures](https://doi.org/10.1038/s41598-019-44886-w)
