import unittest
from fastapi.testclient import TestClient
from app import app
from suite import sample,replay
from test_phase import archive
from projects import scan

class SuiteTests(unittest.TestCase):
    def test_gated_export(self):
        entries=[dict(label=x['label'],code=x['code'],rows=[t['row'] for t in x['assertions']]) for x in sample() if x.get('assertions')]
        result=replay(entries)
        self.assertEqual(len(result['changes']),2)
        entries[1]['rows'][-1][-1]=False
        result=replay(entries)
        self.assertFalse(result['passed'])
        self.assertFalse(result['changes'])

    def test_skip_dynamic_and_conflicting(self):
        result=scan(archive({'m.py':'def f(n): return n>0','test_m.py':
            'def test_f():\n assert f(other())==True\n assert f(4)==True\n assert f(4)==False'}))
        self.assertFalse(result[0].get('assertions'))

    def test_protected(self):
        for path in ('suite','sample'):
            self.assertIn(TestClient(app).post('/'+path,json={}).status_code,(401,503))
