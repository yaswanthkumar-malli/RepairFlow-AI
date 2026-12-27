import io
import unittest
import zipfile
from fastapi.testclient import TestClient
from app import app
from projects import scan
from engine import process


def archive(files):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for name,body in files.items():
            z.writestr(name,body)
    return buf.getvalue()


class PhaseTests(unittest.TestCase):
    def test_public_shell(self):
        html=TestClient(app).get('/').text
        self.assertIn('Asterline',html)
        self.assertIn('/auth/login/google',html)
        self.assertNotIn('function browserRun',html)
        self.assertNotIn('<textarea',html)

    def test_callers_and_snapshot(self):
        raw=archive({'a.py':'def cost(n): return n+1','b.py':'def cart(x): return cost(x)'})
        item=scan(raw)[0]
        self.assertEqual(item['callers'],['b.py / cart'])
        self.assertEqual(item['snapshot'],scan(raw)[0]['snapshot'])
        self.assertNotEqual(item['snapshot'],scan(archive({'a.py':'def cost(n): return n+2'}))[0]['snapshot'])

    def test_invalid_path(self):
        with self.assertRaises(ValueError):
            scan(archive({'../a.py':'def cost(n): return n'}))

    def test_mutation_and_independent_gate(self):
        data=dict(code='def f(x): return x>5',tests=[[5,True],[4,False]])
        good=process(dict(data,hidden=[[6,True]]))
        bad=process(dict(data,hidden=[[6,False]]))
        self.assertEqual(good['patch'],bad['patch'])
        self.assertEqual(good['decision'],'passed')
        self.assertGreater(good['mutation']['additional'],0)
        self.assertEqual(bad['decision'],'rejected')
        self.assertEqual(process(data)['decision'],'unverified')

    def test_foreign_grammar(self):
        for condition in ('x > 0 > 1','x - 1 > 0','x == f(x)'):
            with self.assertRaises(ValueError):
                process(dict(language='javascript',code='function f(x){if ('+condition+'){return true;} return false;}',tests=[[1,True]]))
