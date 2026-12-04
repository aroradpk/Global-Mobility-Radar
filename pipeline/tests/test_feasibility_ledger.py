import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from jobtracker import feasibility_ledger as l

NOW=dt.datetime(2026,12,1,0,tzinfo=dt.timezone.utc)
A=l.SOURCE+"1"
B=l.SOURCE+"2"
D="2026-12-10T00:00:00Z"
class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"ledger.sqlite3"
    def observe(self,now,facts=None,events=None,complete=True,deadline=D):
        facts={} if facts is None else facts
        stamp=l.reserve(self.path,now)
        report={"checkedAt":stamp,"source":l.SOURCE[:-1],"complete":complete,"uniqueObserved":len(facts),
                "checks":[{"status":"success" if complete or i==0 else "failed"} for i in range(3)]}
        return l.finish(self.path,stamp,report,facts,{u:deadline for u in facts},events or {})
    def test_repeat_and_change_and_omission(self):
        self.assertEqual(self.observe(NOW,{A:"a"*64})["newlyObserved"],1)
        r=self.observe(NOW+dt.timedelta(days=1),{A:"a"*64,B:"b"*64})
        self.assertEqual((r["repeatObservations"],r["newlyObserved"]),(1,1))
        r=self.observe(NOW+dt.timedelta(days=2),{A:"c"*64})
        self.assertEqual((r["changedNormalisedFacts"],r["notReobservedClosureUnknown"]),(1,1))
        self.assertEqual(l.status(self.path,NOW+dt.timedelta(days=2))["states"]["not_reobserved"],1)
    def test_removal_preserved(self):
        self.observe(NOW,{A:"a"*64})
        self.observe(NOW+dt.timedelta(days=1),events={"removed":[A]})
        self.observe(NOW+dt.timedelta(days=2))
        self.assertEqual(l.status(self.path,NOW+dt.timedelta(days=2))["states"],{"explicit_removed":1})
    def test_failure_no_mutation(self):
        self.observe(NOW,{A:"a"*64})
        self.assertFalse(self.observe(NOW+dt.timedelta(days=1),events={"removed":[A]},complete=False)["applied"])
        self.assertEqual(l.status(self.path,NOW+dt.timedelta(days=1))["states"],{"observed_unverified":1})
    def test_no_retry_and_missed_date(self):
        self.observe(NOW)
        with self.assertRaises(ValueError):
            l.reserve(self.path,NOW+dt.timedelta(hours=4))
        with self.assertRaises(ValueError):
            l.reserve(self.path,NOW+dt.timedelta(days=12))
        self.assertEqual(l.status(self.path,NOW+dt.timedelta(days=2))["missedDates"],["2026-12-02"])
    def test_elapsed_deadline_is_not_removal(self):
        self.observe(NOW,{A:"a"*64},deadline="2026-12-01T10:00:00Z")
        r=self.observe(NOW+dt.timedelta(days=1))
        self.assertEqual(r["elapsedDeadlineIds"],1)
        self.assertEqual(l.status(self.path,NOW+dt.timedelta(days=1))["states"],{"deadline_elapsed":1})
    def test_status_no_file(self):
        self.assertEqual(l.status(self.path,NOW)["runs"],[])
        self.assertFalse(self.path.exists())
    def test_crash_reservation_prevents_immediate_retry(self):
        l.reserve(self.path,NOW)
        with self.assertRaises(ValueError):
            l.reserve(self.path,NOW+dt.timedelta(hours=1))
        self.assertEqual(l.status(self.path,NOW)["runs"][0]["result"],"started")

    @unittest.skipUnless(os.name == "posix", "POSIX permission guard")
    def test_status_rejects_non_private_ledger(self):
        l.reserve(self.path,NOW)
        self.path.chmod(0o644)
        with self.assertRaisesRegex(ValueError,"owner-only"):
            l.status(self.path,NOW)
    @unittest.skipUnless(os.name == "posix", "POSIX symlink semantics")
    def test_status_rejects_dangling_symlink(self):
        self.path.symlink_to(self.path.parent / "missing.sqlite3")
        with self.assertRaisesRegex(ValueError,"symlink"):
            l.status(self.path,NOW)
