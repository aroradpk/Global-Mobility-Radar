"""Bounded evaluation only. No scheduler, paid provider or customer delivery."""
import argparse
import datetime as dt
import json
import time
from pathlib import Path
from . import jobsearch_preview as preview

def observe(getter=preview.get, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    start = time.monotonic()
    checks = []
    rows, evidence = {}, {}
    duplicates = 0
    for query in preview.QUERIES:
        try:
            raw = preview.fetch_search(query, getter)
            snap = preview.snapshot(raw, now)
            checks.append({"query": query, "status": "success", "raw": len(raw["hits"]), "retained": len(snap["rows"])})
            for row in snap["rows"]:
                if row[0] in rows:
                    duplicates += 1
                rows[row[0]] = row
                evidence[row[0]] = snap["evidence"][row[0]]
        except (OSError, ValueError, TypeError) as exc:
            checks.append({"query": query, "status": "failed", "errorType": type(exc).__name__})
    stamp = now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    complete = all(c["status"] == "success" for c in checks)
    report = {"source": preview.SOURCE, "country": "SE", "checkedAt": stamp, "scope": "bounded evaluation, not exhaustive",
              "checks": checks, "complete": complete, "uniqueObserved": len(rows), "duplicateObservations": duplicates,
              "seconds": round(time.monotonic()-start, 2), "commercialDelivery": False}
    snapshot = {"generatedAt": stamp,"fields": preview.FIELDS,"rows": list(rows.values()),"evidence": evidence}
    return report, snapshot

def evaluation_allowed(today):
    registry = json.loads((Path(__file__).resolve().parent.parent / "config" / "commercial-source-reviews.json").read_text(encoding="utf-8"))
    entries = [s for s in registry["sources"] if s["id"] == preview.SOURCE]
    reviewed = dt.date.fromisoformat(registry["reviewed"])
    return (registry["version"] == 1 and registry["commercialDeliveryEnabled"] is False
            and len(entries) == 1 and entries[0]["status"] == "approved_bounded_evaluation"
            and entries[0]["license"] == "CC0" and entries[0]["url"] == preview.LICENSE
            and 0 <= (today - reviewed).days <= 90)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--summary-only", action="store_true", help="No persisted vacancy records")
    args = parser.parse_args()
    if not args.live:
        print("Dry run; no requests made.")
        return
    if not evaluation_allowed(dt.datetime.now(dt.timezone.utc).date()):
        parser.exit(2, "Source evaluation not approved or review expired.\n")
    report, snapshot = observe()
    print("FEASIBILITY_REPORT " + json.dumps(report, sort_keys=True))
    if not args.summary_only:
        folder = Path(__file__).resolve().parent.parent / "data" / "feasibility"
        stamp = report["checkedAt"].replace(":", "")
        preview.atomic_json(folder / (stamp + "-report.json"), report)
        if report["complete"]:
            preview.atomic_json(folder / (stamp + "-snapshot.json"), snapshot)
    # Failure must not be mistaken for zero supply.
    if not report["complete"]:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
