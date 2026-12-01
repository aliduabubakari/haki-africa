"""Fetch a Ghana Statistical Service net enrolment reference table."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from urllib.request import Request, urlopen


ENDPOINT = "https://statsbank.statsghana.gov.gh/api/v1/en/Education%28Admin%29/enrollment.px"
TABLE_URL = "https://statsbank.statsghana.gov.gh/pxweb/en/Education%28Admin%29/-/enrollment.px/"
DIMENSIONS = ("year", "variable", "region", "school_level", "gender")


def fetch_reference(year, region, school_level):
    selections = {
        "year": [year],
        "variable": ["Net Enrolment Rate"],
        "region": [region],
        "school_level": [school_level],
        "gender": ["Both sexes", "Boys", "Girls"],
    }
    query = {
        "query": [
            {"code": field, "selection": {"filter": "item", "values": values}}
            for field, values in selections.items()
        ],
        "response": {"format": "json"},
    }
    request = Request(
        ENDPOINT,
        data=json.dumps(query).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    with urlopen(request, timeout=20) as response:
        raw = response.read()
    table = json.loads(raw)
    if tuple(column["code"] for column in table["columns"] if column["type"] == "d") != DIMENSIONS:
        raise ValueError("StatsBank returned unexpected table dimensions")
    rows = []
    for cell in table["data"]:
        value, = cell["values"]
        missing = value in ("..", ".", "...", None)
        key = cell["key"]
        if len(key) != len(DIMENSIONS):
            raise ValueError("StatsBank returned a cell with an unexpected number of dimensions")
        row = dict(zip(DIMENSIONS, key))
        row["value_percent"] = None if missing else float(value)
        row["source_value"] = value
        rows.append(row)
    return {
        "schema_version": 1,
        "row_origin": "published_observed_aggregate",
        "source": "Ghana Statistical Service StatsBank",
        "table_url": TABLE_URL,
        "endpoint": ENDPOINT,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "response_sha256": hashlib.sha256(raw).hexdigest(),
        "query": query,
        "source_metadata": table.get("metadata", []),
        "source_comments": table.get("comments", []),
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", required=True, help="Academic year, for example 2022/23")
    parser.add_argument("--region", required=True, help="Exact StatsBank region name")
    parser.add_argument("--school-level", default="JHS")
    args = parser.parse_args()
    try:
        report = fetch_reference(args.year, args.region, args.school_level)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(f"StatsBank query failed: {exc}")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
