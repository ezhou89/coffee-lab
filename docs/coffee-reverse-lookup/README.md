# Onyx Monarch filter reverse lookup

Run the standalone lookup with Python 3 from the repository root.

```sh
python3 docs/coffee-reverse-lookup/monarch.py "Onyx Monarch Filter"
```

The cup name selects one verified public recipe. The lookup also accepts
`monarch filter` and `onyx coffee lab monarch filter`, ignoring case and
extra spaces. Other cups and methods return an error. It reads no inputs
beyond the cup name and makes no network requests.

## Public card outline

1. **Onyx Coffee Lab · Monarch filter** with the roaster's description and
   the guide link. It describes home brewing. Café bar settings and the
   composition of an individual served cup are unknown.
2. **Published recipe** with 25 g coffee, 400 g water at 200 °F, a 600 µm
   grind reference, the six pours, and the 3:30 drain reference.
3. **Interpretation and missing details** with the calculated 1:16 input
   ratio, the cumulative weight assumption, and unavailable reference
   measurements.
4. **Trial options** with the same beans when available or a labeled
   substitute. Include the tasting steps and the untasted status.

Check the card against [Monarch / Filter in the Onyx brew guide][guide].
Use the links in the lookup output to review the blend description and the
drip-brew study. The tasting descriptors come from the roaster. The substitute
is a starting point for an experiment, and the recipe figures alone cannot
establish similarity.

[guide]: https://onyxcoffeelab.com/pages/brew-guides
