"""Bounded evaluation only. No scheduler, paid provider or customer delivery."""
import argparse
import datetime as dt
import json
import hashlib
import time
from pathlib import Path
from . import jobsearch_preview as preview, feasibility_ledger as ledger

def is_expired(hit, now):
    if not isinstance(hit, dict):
        return False
    try:
        deadline = dt.datetime.fromisoformat(hit["application_deadline"].replace("Z","+00:00"))
        if deadline.tzinfo is None:
            from zoneinfo import ZoneInfo
            deadline = deadline.replace(tzinfo=ZoneInfo("Europe/Stockholm"))
        return deadline <= now
    except (KeyError, AttributeError, ValueError, TypeError):
        return False

def fingerprints(snapshot):
    """Compare only normalised content; not authoritative job publication or removal."""
    fields = snapshot["fields"]
    result = {}
    for row in snapshot["rows"]:
        job = dict(zip(fields,row))
        job.pop("firstSeen",None)
        e = snapshot["evidence"][job["id"]]
        stable = {k:e.get(k,"") for k in ("sourceId","sourceUrl","positive","negative","relocation","status","deadlineAt")}
        stable["descriptionObserved"] = bool(e.get("descriptionCheckedAt"))
        result[job["id"]] = hashlib.sha256(json.dumps([job,stable],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return result

def compare_observations(previous,current):
    old,new = fingerprints(previous),fingerprints(current)
    return {"newlyObserved":len(new.keys()-old.keys()),
            "changedNormalisedFacts":sum(old[k]!=new[k] for k in old.keys()&new.keys()),
            "notReobservedClosureUnknown":len(old.keys()-new.keys())}

def observe(getter=preview.get, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    start = time.monotonic()
    checks = []
    rows, evidence = {}, {}
    duplicates = 0
    tombstones, conflicts, removed_all, expired_all = set(), set(), set(), set()
    for query in preview.QUERIES:
        try:
            raw = preview.fetch_search(query, getter)
            snap = preview.snapshot(raw, now)
            removed_ids = {preview.SOURCE + ":" + str(h.get("id")) for h in raw["hits"] if isinstance(h,dict) and h.get("removed") is True and str(h.get("id","")).isdigit()}
            expired_ids = {preview.SOURCE + ":" + str(h.get("id")) for h in raw["hits"] if is_expired(h,now) and str(h.get("id","")).isdigit()}
            removed_all.update(removed_ids)
            expired_all.update(expired_ids)
            tombstones.update(removed_ids | expired_ids)
            removed = sum(isinstance(h, dict) and h.get("removed") is True for h in raw["hits"])
            expired = sum(is_expired(h, now) for h in raw["hits"])
            checks.append({"query": query, "status": "success", "raw": len(raw["hits"]), "retained": len(snap["rows"]), "removedFlagObservations": removed, "expiredDeadlineObservations": expired})
            for row in snap["rows"]:
                if row[0] in rows:
                    duplicates += 1
                    if rows[row[0]] != row or evidence[row[0]] != snap["evidence"][row[0]]:
                        conflicts.add(row[0])
                rows[row[0]] = row
                evidence[row[0]] = snap["evidence"][row[0]]
        except (OSError, ValueError, TypeError) as exc:
            checks.append({"query": query, "status": "failed", "errorType": type(exc).__name__})
    suppressed = (tombstones | conflicts) & rows.keys()
    for uid in suppressed:
        del rows[uid]
        del evidence[uid]
    stamp = now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    complete = all(c["status"] == "success" for c in checks)
    report = {"source": preview.SOURCE, "country": "SE", "checkedAt": stamp, "scope": "bounded evaluation, not exhaustive",
              "checks": checks, "complete": complete, "uniqueObserved": len(rows), "duplicateObservations": duplicates, "suppressedConflictingOrClosedIds": len(suppressed),
              "seconds": round(time.monotonic()-start, 2), "commercialDelivery": False}
    snapshot = {"generatedAt": stamp,"fields": preview.FIELDS,"rows": list(rows.values()),"evidence": evidence,
                "lifecycle": {"removed": sorted(removed_all), "expired": sorted(expired_all), "conflicts": sorted(conflicts)}}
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
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--summary-only", action="store_true", help="No persisted vacancy records")
    modes.add_argument("--metadata-only", action="store_true", help="Private pilot ledger only; no vacancy text or snapshots")
    modes.add_argument("--ledger-status", action="store_true", help="Read private ledger summary without network")
    args = parser.parse_args()
    db = Path(__file__).resolve().parent.parent / "data" / "feasibility" / "observation-metadata.sqlite3"
    if args.ledger_status:
        if args.live:
            parser.error("--ledger-status cannot be combined with --live")
        print(json.dumps(ledger.status(db, dt.datetime.now(dt.timezone.utc)), sort_keys=True))
        return
    if not args.live:
        print("Dry run; no requests made.")
        return
    if not evaluation_allowed(dt.datetime.now(dt.timezone.utc).date()):
        parser.exit(2, "Source evaluation not approved or review expired.\n")
    if args.metadata_only:
        now = dt.datetime.now(dt.timezone.utc)
        try:
            stamp = ledger.reserve(db, now)
        except (ValueError, OSError, ledger.sqlite3.Error) as exc:
            parser.exit(2, "Metadata observation not started: " + type(exc).__name__ + ": " + str(exc) + "\n")
        report, snapshot = observe(now=now)
        report["metadataLedger"] = ledger.finish(db, stamp, report, fingerprints(snapshot),
             {uid:e.get("deadlineAt") for uid,e in snapshot["evidence"].items()},snapshot["lifecycle"])
    else:
        report, snapshot = observe()
    if not args.summary_only and not args.metadata_only:
        folder = Path(__file__).resolve().parent.parent / "data" / "feasibility"
        stamp = report["checkedAt"].replace(":", "")
        prior = sorted(p for p in folder.glob("*-snapshot.json") if p.name < stamp + "-snapshot.json")
        if report["complete"] and prior:
            try:
                report["comparisonToPreviousCompleteObservation"] = compare_observations(json.loads(prior[-1].read_text(encoding="utf-8")),snapshot)
            except (OSError,ValueError,TypeError,KeyError):
                report["comparisonToPreviousCompleteObservation"] = "unavailable"
        if report["complete"]:
            preview.atomic_json(folder / (stamp + "-snapshot.json"), snapshot)
        preview.atomic_json(folder / (stamp + "-report.json"), report)
    print("FEASIBILITY_REPORT " + json.dumps(report, sort_keys=True))
    # Failure must not be mistaken for zero supply.
    if not report["complete"]:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
