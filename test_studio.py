import unittest
from projects import repository, impact
from ranking import report
from engine import process


class Studio(unittest.TestCase):
    def test_public_links(self):
        for slug in ['team/repo','https://github.com/team/repo/','https://github.com/team/repo.git']:
            self.assertEqual(repository(slug),('team/repo',''))
        self.assertEqual(repository('https://github.com/team/repo/tree/dev'),('team/repo','dev'))
        for invalid in ['https://github.com.example.org/a/b','https://example.org/a/b','team/..','team/repo/blob/main/code.py']:
            with self.assertRaises(ValueError):repository(invalid)

    def test_cyclic_graph(self):
        graph=impact('cost',{'cost':['a / checkout'],'checkout':['b / cart'],'cart':['a / checkout']})
        self.assertEqual([e['depth'] for e in graph],[1,2])

    def test_advisory_rank(self):
        d=dict(code='def f(n): return n>5',tests=[[5,True],[3,False]])
        a=process(dict(d,hidden=[[6,True]]))
        b=process(dict(d,hidden=[[6,False]]))
        self.assertEqual(len(a['preferences']),2)
        self.assertEqual(a['preferences'],b['preferences'])
        self.assertNotEqual(a['decision'],b['decision'])
        self.assertGreater(report()['groups'],0)

    def test_inspection_only(self):
        from projects import scan
        from test_phase import archive
        result=scan(archive({'example.py':'def f(n): return external(n)'}))
        self.assertTrue(result[0]['inspectOnly'])

    def test_import_limits_and_order(self):
        from projects import scan
        from test_phase import archive
        result=scan(archive({'a.py':'@wrap\ndef big(n): return n\ndef small(n): return n>1'}))
        self.assertEqual(result[0]['name'],'small')
        self.assertFalse(result[0]['limit'])
        self.assertIn('Decorators',result[1]['limit'])
