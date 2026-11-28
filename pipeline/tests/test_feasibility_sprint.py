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
