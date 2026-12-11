"""Export the reviewed Córdoba conditions used by the experiment selector."""

import json
from pathlib import Path


def build_reference() -> dict:
    source_path = Path(__file__).with_name("brew_studies") / (
        "cold_brew_grind_time/cordoba-2019-cold-brew-grind-time.json"
    )
    study = json.loads(source_path.read_text(encoding="utf-8"))
    attributes = study["attribute_panel_intensities"]
    measurements = {
        "total_dissolved_solids": study["physicochemical"]["total_dissolved_solids"],
        **{key: attributes[key] for key in ("taste_bitter", "aroma_cocoa", "taste_cocoa")},
    }
    return {
        key: study[key]
        for key in ("id", "source", "url", "license_url", "join_scope", "conditions")
    } | {"measurements": measurements}


if __name__ == "__main__":
    print(json.dumps(build_reference(), sort_keys=True, indent=2, ensure_ascii=False))
