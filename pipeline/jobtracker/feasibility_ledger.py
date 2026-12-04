"""Private, bounded evaluation metadata. No vacancy text, customer data or network."""
import datetime as dt
import os
import re
import sqlite3
from contextlib import closing
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
START, END = dt.date(2026,12,1), dt.date(2026,12,12)
SOURCE = "government:se:jobsearch:"
SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
 stamp TEXT PRIMARY KEY, day TEXT UNIQUE NOT NULL, result TEXT NOT NULL,
 successes INTEGER, failures INTEGER, observed INTEGER);
CREATE TABLE IF NOT EXISTS vacancy(
 id TEXT PRIMARY KEY, fingerprint TEXT, first_seen TEXT, last_seen TEXT,
 deadline TEXT, event TEXT NOT NULL, event_at TEXT NOT NULL,
 verification TEXT NOT NULL DEFAULT 'unverified');
"""
def utc(now):
    if now.tzinfo is None:
        raise ValueError("Timezone required")
    return now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def parse(value):
    if not isinstance(value,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",value):
        raise ValueError("Invalid timestamp")
    t=dt.datetime.strptime(value,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    if utc(t)!=value:
        raise ValueError("Invalid timestamp")
    return t
def valid_id(uid):
    return isinstance(uid,str) and re.fullmatch(re.escape(SOURCE)+r"[0-9]{1,20}",uid) is not None
def connect(path):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    # Exclusive creation, private on POSIX. Refuse symlinks. OS account ACLs matter on Windows.
    if path.is_symlink():
        raise ValueError("Refuse symlink ledger")
    try:
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    except FileExistsError:
        if os.name=="posix" and path.stat().st_mode & 0o077:
            raise ValueError("Ledger permissions must be owner-only")
    else:
        os.close(fd)
    db=sqlite3.connect(path,timeout=5)
    db.executescript(SCHEMA)
    return db
def reserve(path,now):
    stamp=utc(now)
    day=now.astimezone(IST).date()
    if not START<=day<=END:
        raise ValueError("Outside remaining pilot dates")
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        last=db.execute("SELECT stamp FROM runs ORDER BY stamp DESC LIMIT 1").fetchone()
        if last and now-parse(last[0])<dt.timedelta(hours=20):
            raise ValueError("Wait for next daily observation; no retries")
        if db.execute("SELECT 1 FROM runs WHERE day=?",(day.isoformat(),)).fetchone():
            raise ValueError("One attempt per IST date")
        db.execute("INSERT INTO runs(stamp,day,result) VALUES(?,?,'started')",(stamp,day.isoformat()))
    return stamp
def finish(path,stamp,report,facts,deadlines,lifecycle):
    parse(stamp)
    if report.get("checkedAt")!=stamp or report.get("source")!=SOURCE[:-1]:
        raise ValueError("Wrong observation")
    checks=report["checks"]
    if len(checks)!=3 or any(c["status"] not in ("success","failed") for c in checks):
        raise ValueError("Invalid check report")
    successes=sum(c["status"]=="success" for c in checks)
    complete=successes==3
    if report.get("complete") is not complete or len(facts)>60 or len(facts)!=report.get("uniqueObserved"):
        raise ValueError("Invalid observation count")
    for uid,digest in facts.items():
        if not valid_id(uid) or not re.fullmatch(r"[0-9a-f]{64}",digest):
            raise ValueError("Invalid fingerprint")
        if parse(deadlines.get(uid))<=parse(stamp):
            raise ValueError("Observed deadline elapsed")
    if set(deadlines)!=set(facts):
        raise ValueError("Unmatched deadline")
    events={}
    for kind in ("conflicts","expired","removed"):
        ids=lifecycle.get(kind,[])
        if len(ids)>60 or any(not valid_id(uid) for uid in ids):
            raise ValueError("Invalid lifecycle ID")
        for uid in ids:
            events[uid]={"conflicts":"conflict","expired":"deadline_elapsed","removed":"explicit_removed"}[kind]
    if set(facts)&set(events):
        raise ValueError("Contradictory retained observation")
    result={"newlyObserved":0,"changedNormalisedFacts":0,"repeatObservations":0,"notReobservedClosureUnknown":0,
            "explicitRemovalIds":0,"elapsedDeadlineIds":0,"conflictingIds":0}
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT result FROM runs WHERE stamp=?",(stamp,)).fetchone()
        if row!=("started",) or db.execute("SELECT 1 FROM runs WHERE stamp>?",(stamp,)).fetchone():
            raise ValueError("Not latest reserved observation")
        if complete:
            old={r[0]:r[1:] for r in db.execute("SELECT id,fingerprint,first_seen,event,deadline FROM vacancy")}
            for uid,digest in facts.items():
                previous=old.get(uid)
                if not previous or previous[1] is None:
                    result["newlyObserved"]+=1
                elif previous[0]!=digest:
                    result["changedNormalisedFacts"]+=1
                else:
                    result["repeatObservations"]+=1
                db.execute("""INSERT INTO vacancy(id,fingerprint,first_seen,last_seen,deadline,event,event_at)
                   VALUES(?,?,?,?,?,'observed_unverified',?)
                   ON CONFLICT(id) DO UPDATE SET fingerprint=excluded.fingerprint,
                   first_seen=coalesce(vacancy.first_seen,excluded.first_seen),last_seen=excluded.last_seen,
                   deadline=excluded.deadline,event='observed_unverified',event_at=excluded.event_at,
                   verification='unverified'""",(uid,digest,stamp,stamp,deadlines[uid],stamp))
            for uid,event in events.items():
                db.execute("""INSERT INTO vacancy(id,event,event_at) VALUES(?,?,?)
                   ON CONFLICT(id) DO UPDATE SET event=excluded.event,event_at=excluded.event_at,
                   verification='unverified'""",(uid,event,stamp))
                result[{"explicit_removed":"explicitRemovalIds","deadline_elapsed":"elapsedDeadlineIds","conflict":"conflictingIds"}[event]]+=1
            # A missing observation is never closure. Only a recorded deadline may elapse.
            for uid,(_,first,previous_event,deadline) in old.items():
                if uid in facts or uid in events or not first:
                    continue
                if previous_event in ("observed_unverified","not_reobserved"):
                    if deadline and deadline<=stamp:
                        event="deadline_elapsed"
                        result["elapsedDeadlineIds"]+=1
                    else:
                        event="not_reobserved"
                        result["notReobservedClosureUnknown"]+=1
                    db.execute("UPDATE vacancy SET event=?,event_at=?,verification='unverified' WHERE id=?",(event,stamp,uid))
        db.execute("UPDATE runs SET result=?,successes=?,failures=?,observed=? WHERE stamp=?",
                   ("complete" if complete else "failed",successes,3-successes,len(facts),stamp))
    return {**result,"applied":complete,"independentlyVerified":0}
def status(path,now):
    today=now.astimezone(IST).date()
    runs=[]
    counts={}
    if path.is_symlink():
        raise ValueError("Refuse symlink ledger")
    if path.exists():
        # Apply the same privacy guard to read-only status as to writes.
        if os.name=="posix" and path.stat().st_mode & 0o077:
            raise ValueError("Ledger permissions must be owner-only")
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            runs=[dict(zip(("stamp","day","result","successes","failures","observed"),r)) for r in db.execute("SELECT stamp,day,result,successes,failures,observed FROM runs ORDER BY stamp")]
            counts=dict(db.execute("SELECT event,count(*) FROM vacancy GROUP BY event"))
    days={r["day"] for r in runs}
    missed=[(START+dt.timedelta(days=i)).isoformat() for i in range((END-START).days+1)
            if START+dt.timedelta(days=i)<today and (START+dt.timedelta(days=i)).isoformat() not in days]
    return {"scope":"Remaining pilot only; prior ephemeral observations not backfilled","runs":runs,"missedDates":missed,"states":counts,"commercialDelivery":False}
