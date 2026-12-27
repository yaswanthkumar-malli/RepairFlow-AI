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
        report=process(dict(language='javascript',code='function f(x){if (x - 1 > 0){return true;} return false;}',tests=[[1,False],[2,True]]))
        self.assertTrue(all(row['ok'] for row in report['before']))
        for condition in ('x > 0 > 1','x == f(x)'):
            with self.assertRaises(ValueError):
                process(dict(language='javascript',code='function f(x){if ('+condition+'){return true;} return false;}',tests=[[1,True]]))

    def test_disagreement_without_oracle_leakage(self):
        d=dict(code='def f(x): return x>5',tests=[[5,True],[3,False]])
        first=process(dict(d,hidden=[[6,True]]))
        second=process(dict(d,hidden=[[6,False]]))
        self.assertEqual(first['comparison'],second['comparison'])
        witness=first['comparison']['options'][0]['witness']
        self.assertEqual(witness['inputs'],[6])
        self.assertNotEqual(witness['selected'],witness['alternative'])

    def test_foreign_alternatives_keep_language(self):
        for language,head in [('java','int f(int x)'),('javascript','function f(x)')]:
            r=process(dict(language=language,code=head+' { if (x > 5) { return 1; } return 0; }',tests=[[5,1],[3,0]]))
            option=r['comparison']['options'][0]
            self.assertTrue(option['source'].startswith(head))
            self.assertIsNotNone(option['witness'])

    def test_project_ownership(self):
        from snapshots import snapshot
        from unittest.mock import patch
        original=dict(language='python',code='def sample(x): return x',spec='private',tests=[[1,1]],hidden=[])
        with patch.dict('os.environ',{'REPAIRFLOW_SESSION_SECRET':'k'*48}):
            owner=['google','123']
            file=snapshot('snapshot',owner,original)
            self.assertNotIn('sample',file['token'])
            self.assertEqual(snapshot('restore',owner,file),original)
            for other in [['google','124'],['microsoft','123']]:
                with self.assertRaises(ValueError):snapshot('restore',other,file)
            with self.assertRaises(ValueError):snapshot('restore',owner,{'token':file['token'][5:]})

    def test_comparison_and_access(self):
        from benchmark import comparison
        from collections import Counter
        rows=comparison()
        for lang in ['python','java','javascript']:
            self.assertEqual(Counter(r['decision'] for r in rows if r['language']==lang),{'passed':3,'rejected':1})
        client=TestClient(app)
        for route in ['/snapshot','/restore']:
            self.assertIn(client.post(route,json={}).status_code,(401,503))
        self.assertIn(client.get('/comparison').status_code,(401,503))
