import datetime as dt
import json
import unittest
import urllib.error
from jobtracker import feasibility_sprint as sprint
from tests.test_jobsearch_preview import HIT, NOW

class FeasibilityTests(unittest.TestCase):
    def test_counts_unique_observations(self):
        def get(url, limit):
            return b'User-agent: *\nDisallow:' if url.endswith('/robots.txt') else json.dumps({'hits':[HIT]}).encode()
        report, snapshot = sprint.observe(get, NOW)
        self.assertTrue(report['complete'])
        self.assertEqual(report['uniqueObserved'], 1)
        self.assertEqual(report['duplicateObservations'], 2)
        self.assertEqual(len(snapshot['rows']), 1)
    def test_failure_distinct_from_zero_supply(self):
        def fail(url, limit):
            raise urllib.error.URLError('synthetic')
        report, _ = sprint.observe(fail, NOW)
        self.assertFalse(report['complete'])
        self.assertEqual(len(report['checks']), 3)
        self.assertTrue(all(c['status']=='failed' for c in report['checks']))

    def test_explicit_deadline_and_removal_counts(self):
        expired = {**HIT,'id':'124','application_deadline':'2020-01-01'}
        removed = {**HIT,'id':'125','removed':True}
        def get(url, limit):
            return b'User-agent: *\nDisallow:' if url.endswith('/robots.txt') else json.dumps({'hits':[HIT,expired,removed]}).encode()
        report, _ = sprint.observe(get, NOW)
        self.assertEqual(report['checks'][0]['removedFlagObservations'],1)
        self.assertEqual(report['checks'][0]['expiredDeadlineObservations'],1)
        self.assertEqual(report['uniqueObserved'],1)

    def test_observation_change_is_not_authoritative_closure(self):
        from jobtracker import jobsearch_preview as preview
        old = preview.snapshot({'hits':[HIT]},NOW)
        new = preview.snapshot({'hits':[{**HIT,'headline':'Senior Software Engineer'}]},NOW+dt.timedelta(days=1))
        self.assertEqual(sprint.compare_observations(old,new),{'newlyObserved':0,'changedNormalisedFacts':1,'notReobservedClosureUnknown':0})
        empty = preview.snapshot({'hits':[]},NOW)
        self.assertEqual(sprint.compare_observations(old,empty)['notReobservedClosureUnknown'],1)

    def test_removal_in_another_query_overrides_observed_open(self):
        calls = 0
        def get(url, limit):
            nonlocal calls
            if url.endswith('/robots.txt'):
                return b'User-agent: *\nDisallow:'
            calls += 1
            return json.dumps({'hits':[HIT if calls==1 else {**HIT,'removed':True}]}).encode()
        report, snap = sprint.observe(get,NOW)
        self.assertEqual(report['suppressedConflictingOrClosedIds'],1)
        self.assertEqual(snap['rows'],[])

    def test_conflicting_duplicate_is_not_silently_overwritten(self):
        calls = 0
        def get(url, limit):
            nonlocal calls
            if url.endswith('/robots.txt'):
                return b'User-agent: *\nDisallow:'
            calls += 1
            return json.dumps({'hits':[HIT if calls==1 else {**HIT,'headline':'Senior Software Engineer'}]}).encode()
        report, snap = sprint.observe(get,NOW)
        self.assertEqual(report['suppressedConflictingOrClosedIds'],1)
        self.assertEqual(snap['rows'],[])
