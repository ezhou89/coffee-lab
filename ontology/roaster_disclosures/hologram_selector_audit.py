"""Inventory the factual component panels in Counter Culture's public Hologram selector."""

import argparse
from collections import Counter
from datetime import date
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

SOURCE = "https://counterculturecoffee.com/products/12-oz-hologram"
PRODUCT = "product:counter-culture:hologram"
PANEL_CLASS = "js-blend-container"
COMPONENT = re.compile(r"([1-9]\d?|100)%\s+(.+),\s+([^,]+)")
COUNTRY_LABELS = {"Colombia", "Ethiopia", "Guatemala", "Honduras", "Kenya", "Nicaragua", "Peru", "Uganda"}


class BlendSelector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.options = []
        self.panels = []
        self.in_options = False
        self.depth = 0
        self.paragraph = None

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "select" and fields.get("id") == "blend-components":
            self.in_options = True
        if self.in_options and tag == "option":
            self.options.append({"value": fields.get("value"), "selected": "selected" in fields})
        if tag == "div" and PANEL_CLASS in fields.get("class", "").split():
            if self.depth:
                raise ValueError("Nested component panel requires source review")
            self.depth = 1
            self.panels.append({"value": fields.get("data-date"), "paragraphs": []})
        elif self.depth and tag == "div":
            self.depth += 1
        if self.depth and tag == "p":
            self.paragraph = []
            self.panels[-1]["paragraphs"].append(self.paragraph)

    def handle_data(self, data):
        if self.paragraph is not None:
            self.paragraph.append(data)

    def handle_endtag(self, tag):
        if tag == "select":
            self.in_options = False
        if tag == "p":
            self.paragraph = None
        if self.depth and tag == "div":
            self.depth -= 1
            if not self.depth:
                self.paragraph = None


def capture(html, observed_on):
    selector = BlendSelector()
    selector.feed(html)
    selector.close()
    if not selector.options or not selector.panels or selector.depth:
        raise ValueError("Missing or incomplete selector markup")
    panels = [
        {"value": panel["value"], "paragraphs": ["".join(parts) for parts in panel["paragraphs"]]}
        for panel in selector.panels
    ]
    return {
        "url": SOURCE,
        "observed_on": date.fromisoformat(observed_on).isoformat(),
        "html_sha256": hashlib.sha256(html.encode("utf-8")).hexdigest(),
        "options": selector.options,
        "panels": panels,
    }


def inventory(capture_data):
    panels = capture_data["panels"]
    options = capture_data["options"]
    panel_counts = Counter(row["value"] for row in panels)
    option_counts = Counter(row["value"] for row in options)
    sequence_agrees = [row["value"] for row in panels] == [row["value"] for row in options]
    selected_labels = [row["value"] for row in options if row["selected"]]
    selected = selected_labels[0] if len(selected_labels) == 1 else None
    seen = Counter()
    records = []
    for ordinal, panel in enumerate(panels, 1):
        label = panel["value"]
        seen[label] += 1
        locator = {
            "dom_class": PANEL_CLASS, "data_date": label,
            "panel_ordinal": ordinal, "same_label_occurrence": seen[label],
        }
        linked_unambiguously = bool(label) and panel_counts[label] == option_counts[label] == 1
        components = []
        reasons = []
        blank_ordinals = []
        if not label:
            reasons.append({"issue": "missing_date_label"})
        for paragraph_ordinal, paragraph in enumerate(panel["paragraphs"], 1):
            value = " ".join(paragraph.split())
            if not value:
                blank_ordinals.append(paragraph_ordinal)
                continue
            match = COMPONENT.fullmatch(value)
            if not match or match[3] not in COUNTRY_LABELS:
                reasons.append({
                    "issue": "ambiguous_country_label" if match else "unrecognized_component_format",
                    "paragraph_ordinal": paragraph_ordinal,
                    "source_text": paragraph,
                })
                continue
            components.append({"percent": int(match[1]), "supplier_label": match[2], "country": match[3]})
        if not reasons and sum(row["percent"] for row in components) != 100:
            reasons.append({"issue": "component_percentages_do_not_total_100"})
        record = {
            "locator": locator,
            "selector_match": "unique_source_label" if linked_unambiguously else "ambiguous",
            "source_selected_at_observation": label == selected if linked_unambiguously and selected else None,
            "calendar_year": None,
            "blank_paragraph_ordinals": blank_ordinals,
        }
        if reasons:
            record.update(status="unresolved", reasons=reasons)
        else:
            fingerprint = json.dumps([label, components], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            digest = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()
            record.update(status="reviewed_component_disclosure", components=components,
                          content_digest=digest, id=f"{PRODUCT}:composition:{digest}:{seen[label]}")
        records.append(record)
    return {
        "schema_version": 1,
        "product_id": PRODUCT,
        "url": capture_data["url"],
        "observed_on": capture_data["observed_on"],
        "html_sha256": capture_data["html_sha256"],
        "coverage": {
            "options": len(options), "panels": len(panels), "option_and_panel_order_agree": sequence_agrees,
            "reviewed_disclosures": sum(row["status"] == "reviewed_component_disclosure" for row in records),
            "unresolved_disclosures": sum(row["status"] == "unresolved" for row in records),
            "duplicate_panel_labels": sorted(label for label, count in panel_counts.items() if label and count > 1),
            "duplicate_option_labels": sorted(label for label, count in option_counts.items() if label and count > 1),
            "options_without_exact_panel_count": [
                {"label": label, "options": count, "panels": panel_counts[label]}
                for label, count in option_counts.items() if panel_counts[label] != count
            ],
        },
        "limits": "Labels omit calendar year; date intervals can overlap. Supplier labels do not identify lots, cultivars, recipes or cups.",
        "records": records,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="action", required=True)
    capture_parser = subparsers.add_parser("capture")
    capture_parser.add_argument("--observed-on", required=True)
    replay_parser = subparsers.add_parser("replay")
    replay_parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    if args.action == "capture":
        result = capture(sys.stdin.buffer.read().decode("utf-8"), args.observed_on)
    else:
        result = inventory(json.loads(args.fixture.read_text(encoding="utf-8")))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
