"""Extract attributed Coffea variety registration facts from the USDA AMS monthly report."""

import argparse
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from urllib.request import urlopen
from xml.etree import ElementTree
from zipfile import ZipFile

LANDING = "https://www.ams.usda.gov/services/plant-variety-protection/application-status"
REPORT = "https://www.ams.usda.gov/sites/default/files/media/USPVPApplicationStatusReport.xlsx"
RIGHTS = "https://www.ams.usda.gov/about-ams/privacy"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
FIELDS = {
    "Application #": "application_number",
    "Variety Name": "registered_name",
    "Experimental Name": "experimental_name",
    "Scientific Name": "taxon_as_recorded",
    "Common Name": "common_name",
    "Application Date": "application_date",
    "Certificate Status": "certificate_status",
    "Status Date": "status_date",
    "Issued Date": "issued_date",
}
DATES = ("application_date", "status_date", "issued_date")


def string_values(element):
    return "".join(node.text or "" for node in element.iter(NS + "t")).strip()


def cell_value(cell, shared_strings):
    value = cell.findtext(NS + "v", default="")
    if cell.get("t") == "s":
        return shared_strings[int(value)]
    return value.strip() or string_values(cell)


def capture_rows(sheet, shared_strings):
    columns = {}
    registrations = []
    application_count = 0
    for row in sheet.iter(NS + "row"):
        if not columns:
            header = {cell_value(cell, shared_strings): re.match("[A-Z]+", cell.get("r"))[0]
                      for cell in row.findall(NS + "c")}
            if FIELDS.keys() <= header.keys():
                columns = {header[label]: field for label, field in FIELDS.items()}
            continue
        values = {key: "" for key in FIELDS.values()}
        for cell in row.findall(NS + "c"):
            column = re.match("[A-Z]+", cell.get("r"))[0]
            if column in columns:
                values[columns[column]] = cell_value(cell, shared_strings)
        number = values["application_number"]
        if not number.isascii() or not number.isdecimal():
            continue
        application_count += 1
        if not re.match(r"^coffea(?:\s|$)", values["taxon_as_recorded"], re.I):
            continue
        for field in DATES:
            if values[field]:
                values[field] = datetime.strptime(values[field], "%m/%d/%Y").date().isoformat()
            else:
                values[field] = None
        registrations.append({
            "id": f"usda-pvpo:{number}",
            "kind": "variety_registration",
            "disposition": "imported",
            "url": LANDING,
            "source_row": int(row.get("r")),
            **values,
        })
    return application_count, registrations


def extract(data, last_modified):
    applications = 0
    registrations = []
    selected_sheets = 0
    with ZipFile(BytesIO(data)) as workbook:
        entries = workbook.namelist()
        # Limit expanded XML before decoding the public workbook.
        if sum(item.file_size for item in workbook.infolist()) > 45_000_000:
            raise ValueError("Workbook exceeds the expected expanded size")
        shared_strings = []
        if "xl/sharedStrings.xml" in entries:
            shared = ElementTree.fromstring(workbook.read("xl/sharedStrings.xml"))
            shared_strings = [string_values(item) for item in shared.findall(NS + "si")]
        for path in entries:
            if not re.fullmatch(r"xl/worksheets/sheet[0-9]+\.xml", path):
                continue
            sheet = ElementTree.fromstring(workbook.read(path))
            count, rows = capture_rows(sheet, shared_strings)
            if count:
                selected_sheets += 1
                applications += count
                for row in rows:
                    row["source_sheet_path"] = path
                    registrations.append(row)
    if not selected_sheets:
        raise ValueError("The published application table was not found")
    if len({row["application_number"] for row in registrations}) != len(registrations):
        raise ValueError("Duplicate Coffea application number")
    return {
        "schema_version": 1,
        "source_family": "usda_ams_coffea_plant_variety_protection_applications",
        "coverage_scope": "Rows with scientific name in genus Coffea in the USDA AMS monthly workbook.",
        "provider": "USDA Agricultural Marketing Service Plant Variety Protection Office",
        "source_url": LANDING,
        "artifact_url": REPORT,
        "rights_url": RIGHTS,
        "artifact_sha256": sha256(data).hexdigest(),
        "artifact_last_modified": last_modified,
        "sheets_counted": selected_sheets,
        "application_rows_examined": applications,
        "coffee_registration_rows_imported": len(registrations),
        "prepared_cup_rows_imported": 0,
        "records": sorted(registrations, key=lambda row: row["id"]),
    }


def refresh():
    with urlopen(REPORT, timeout=25) as response:
        data = response.read(15_000_001)
        last_modified = response.headers.get("Last-Modified")
    if len(data) > 15_000_000:
        raise ValueError("Workbook exceeds the expected download size")
    return extract(data, last_modified)


def diff(before, after):
    source = "usda_ams_coffea_plant_variety_protection_applications"
    if before["source_family"] != source or after["source_family"] != source:
        raise ValueError("Compare USDA AMS Coffea report snapshots")
    by_id = {row["id"]: row for row in before["records"]}
    current = {row["id"]: row for row in after["records"]}
    provenance_fields = {"source_row", "source_sheet_path"}
    return {
        "added": sorted(current.keys() - by_id.keys()),
        "removed": sorted(by_id.keys() - current.keys()),
        "changed": {
            identifier: fields
            for identifier in sorted(by_id.keys() & current.keys())
            if (fields := sorted(field for field in by_id[identifier].keys() | current[identifier].keys()
                                 if field not in provenance_fields
                                 and by_id[identifier].get(field) != current[identifier].get(field)))
        },
        "artifact_changed": before["artifact_sha256"] != after["artifact_sha256"],
    }


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("refresh")
    comparison = commands.add_parser("diff")
    comparison.add_argument("before")
    comparison.add_argument("after")
    lookup = commands.add_parser("show")
    lookup.add_argument("snapshot")
    lookup.add_argument("name_or_number")
    args = parser.parse_args()
    if args.command == "refresh":
        output = refresh()
    elif args.command == "diff":
        output = diff(load(args.before), load(args.after))
    else:
        value = args.name_or_number.strip().casefold()
        fields = ("application_number", "registered_name", "experimental_name")
        output = [row for row in load(args.snapshot)["records"]
                  if value in {row[field].casefold() for field in fields}]
    print(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
