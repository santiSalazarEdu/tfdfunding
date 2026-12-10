"""Rebuild the public metadata sample or validate the committed snapshot offline."""
import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from statistics import median
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent
FIELDS = "source identifier type geography year status opens closes group".split()
SNAPSHOT = date(2026, 12, 9)
SEARCH = "https://api.grants.gov/v1/api/search2"
MINCIENCIAS = "https://minciencias.gov.co/convocatorias/todas"
OGRANTS = "https://www.ogrants.org/export.dat"
FID = "https://fundinnovation.dev/en/launch-project"
TYPES = {"opportunity", "submitted_proposal", "application_form", "budget_template"}


def iso(raw):
    return datetime.strptime(raw, "%m/%d/%Y").date().isoformat() if raw else ""


def row(source, identifier, kind, geo, year="", status="", opens="", closes="", group=""):
    return dict(zip(FIELDS, [source, identifier, kind, geo, year, status, opens, closes, group]))


def collect():
    # Dependencies are needed only to update the snapshot.
    import requests
    from bs4 import BeautifulSoup
    session = requests.Session()
    session.headers["User-Agent"] = "TFD-Funding-research/1.0 (public grant metadata)"
    rows = []
    ids = set()

    def add(record):
        key = record["source"], record["identifier"]
        if key not in ids:
            ids.add(key)
            rows.append(record)

    offset = 0
    count_us = 0
    while count_us < 2000:
        result = session.post(SEARCH, json={"startRecordNum": offset, "rows": 250,
            "oppStatuses": "forecasted|posted|closed|archived", "sortBy": "openDate|desc"}, timeout=35)
        result.raise_for_status()
        batch = result.json()["data"]["oppHits"]
        if not batch or offset > 100000:
            raise ValueError("Insufficient complete public opportunity history")
        for item in batch:
            opened = iso(item["openDate"])
            if not opened or date.fromisoformat(opened) > SNAPSHOT:
                continue
            item_id = str(item["id"])
            if ("grants.gov", item_id) in ids:
                continue
            add(row("grants.gov", item_id, "opportunity", "US", opened[:4],
                    item["oppStatus"], opened, iso(item.get("closeDate")), item["agencyCode"]))
            count_us += 1
            if count_us == 2000:
                break
        offset += len(batch)

    for page in range(20):
        response = session.get(MINCIENCIAS, params={"page": page}, timeout=25)
        response.raise_for_status()
        table = BeautifulSoup(response.content, "html.parser").select_one("table.views-table")
        if not table:
            raise ValueError(f"Missing Minciencias table on page {page}")
        for tr in table.select("tbody tr"):
            link = tr.select_one("td.views-field-title a[href]")
            number = tr.select_one("td.views-field-field-numero")
            date_cell = tr.select_one("td.views-field-field-fecha-de-apertura")
            if not link or not number or not date_cell:
                raise ValueError("Changed Minciencias table")
            years = re.findall(r"\b(?:19|20)\d\d\b", date_cell.get_text(" ", strip=True))
            add(row("minciencias", urljoin(MINCIENCIAS, link["href"]), "opportunity", "CO",
                    years[-1] if years else ""))

    response = session.get(OGRANTS, timeout=30)
    response.raise_for_status()
    # Metadata only, never download proposal prose or store author/contact fields.
    titles_seen = set()
    for entry in csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")), delimiter="|"):
        identity = "|".join(" ".join(entry[key].lower().split()) for key in ("funder", "title", "year", "author"))
        if not entry.get("link") or not entry.get("title") or identity in titles_seen:
            continue
        titles_seen.add(identity)
        source_id = hashlib.sha256(entry["id"].encode("utf-8")).hexdigest()[:20]
        status = entry["status"].strip().lower()
        if status.startswith(("unfunded", "not funded")):
            status = "unfunded"
        elif status not in {"funded", "partially funded"}:
            status = "unknown"
        add(row("ogrants", source_id, "submitted_proposal", "unspecified", entry["year"], status))

    response = session.get(FID, timeout=25)
    response.raise_for_status()
    html = BeautifulSoup(response.content, "html.parser")
    for label, kind in (("application form","application_form"), ("budget template","budget_template")):
        matches = [a for a in html.select("a[href]") if label in a.get_text(" ",strip=True).lower()
                   and re.search(r"\.(docx?|xlsx?)(?:\?|$)", a["href"], re.I)]
        if len(matches) != 1:
            raise ValueError(f"Verify current official FID {label}")
        asset = urljoin(FID, matches[0]["href"])
        doc = session.get(asset, timeout=30)
        doc.raise_for_status()
        if not (doc.content.startswith(b"PK") or doc.content.startswith(bytes.fromhex("d0cf11e0"))):
            raise ValueError("Invalid FID office document")
        add(row("fid", asset, kind, "multiple"))
    return rows


def summary(rows):
    keys = [(r["source"],r["identifier"]) for r in rows]
    if len(keys) != len(set(keys)) or len(rows) < 2000:
        raise ValueError("Corpus must contain at least 2,000 unique source records")
    if set(r["type"] for r in rows) != TYPES:
        raise ValueError("Missing expected record type")
    us = [r for r in rows if r["source"] == "grants.gov"]
    days = [(date.fromisoformat(r["closes"]) - date.fromisoformat(r["opens"])).days
            for r in us if r["closes"] and r["opens"]]
    nonnegative = [n for n in days if n >= 0]
    proposals = [r for r in rows if r["type"] == "submitted_proposal"]
    return {
        "cutoff_us_opportunity_open_date": SNAPSHOT.isoformat(), "unique": len(rows),
        "by_type": dict(sorted(Counter(r["type"] for r in rows).items())),
        "by_source": dict(sorted(Counter(r["source"] for r in rows).items())),
        "us_agency_codes": len({r["group"] for r in us if r["group"]}),
        "us_without_close_date": sum(not r["closes"] for r in us),
        "us_negative_windows_excluded_from_median": len(days) - len(nonnegative),
        "us_median_calendar_days_open_to_close": median(nonnegative),
        "us_windows_at_most_30_days": sum(0 <= n <= 30 for n in days),
        "us_status_at_collection": dict(sorted(Counter(r["status"] for r in us).items())),
        "proposal_reported_outcomes": dict(sorted(Counter(r["status"] for r in proposals).items())),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--refresh", action="store_true", help="Fetch current sources and replace snapshot")
    args = p.parse_args()
    csv_path = ROOT / "records.csv"
    stats_path = ROOT / "counts.json"
    if args.refresh:
        data = collect()
        stats = summary(data)
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(data, key=lambda d: (d["source"], d["identifier"])))
        csv_path.write_text(output.getvalue(), encoding="utf-8")
        stats["sha256"] = hashlib.sha256(csv_path.read_bytes()).hexdigest()
        stats_path.write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n")
    else:
        with csv_path.open(encoding="utf-8", newline="") as f:
            stats = summary(list(csv.DictReader(f)))
        stats["sha256"] = hashlib.sha256(csv_path.read_bytes()).hexdigest()
        if stats != json.loads(stats_path.read_text()):
            raise ValueError("Counts or checksum differ from committed metadata")
    print(json.dumps(stats, indent=2, ensure_ascii=False))
