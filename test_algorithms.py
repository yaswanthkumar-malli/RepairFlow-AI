import json
import unittest
from pathlib import Path
from html.parser import HTMLParser

from engine import process
from algorithms import parse, run, query
from projects import scan
from test_phase import archive

class AlgorithmTests(unittest.TestCase):
    def test_examples(self):
        for name,code,spec,tests,hidden in json.loads(Path('algorithm_examples.json').read_text()):
            with self.subTest(name=name):
                data=dict(code=code,tests=tests,hidden=hidden,language='sql' if name.startswith('SQL') else 'python')
                before=json.dumps(data)
                preview=process(dict(data,preview=True))
                self.assertFalse(all(x['ok'] for x in preview['before']))
                result=process(data)
                self.assertEqual(result['decision'],'passed')
                self.assertTrue(all(x['ok'] for x in result['after']+result['checks']))
                self.assertEqual(json.dumps(data),before)
                again=process(dict(data,code=result['patch']))
                self.assertTrue(all(x['ok'] for x in again['before']+again['checks']))

    def test_inputs_and_limits(self):
        for code in ['open(x)','x.__class__','eval(x)','f(x)','x.read()','[i for i in x]']:
            with self.assertRaises(ValueError):parse('def f(x): return '+code)
        self.assertEqual(run(parse('def f(x):\n while True: x=1\n return x'),[1])[2],'TimeoutError')
        for expr in ('x**100','[1]*1000000','list(range(99999))'):
            self.assertIsNotNone(run(parse('def f(x): return '+expr),[3])[2])

    def test_extended_values(self):
        for expr,x,answer in [('x[::-1]','abc','cba'),('x[0]',[42],42),
                              ('x["id"]',{'id':4},4),('x ** 2',5,25),
                              ('sorted(x)',[4,2],[2,4]),('x.split()', 'one two',['one','two'])]:
            self.assertTrue(process(dict(code='def f(x): return '+expr,tests=[[x,answer]]))['before'][0]['ok'])
        self.assertFalse(scan(archive({'demo.py':'def f(x): return sorted(x)'}))[0]['inspectOnly'])

    def test_sql_constraints(self):
        for text in ('DROP TABLE orders','SELECT * FROM orders','SELECT COUNT(*) FROM orders WHERE id > ?; DELETE FROM orders'):
            with self.assertRaises(ValueError):query(text)
        report=process(dict(code='SELECT SUM(amount) FROM orders WHERE id >= ?',language='sql',tests=[[4,110]]))
        self.assertTrue(report['before'][0]['ok'])

    def test_hidden_rejection(self):
        data=dict(code='def f(x): return x.upper()',tests=[['A','a']],hidden=[['B','wrong']])
        self.assertEqual(process(data)['decision'],'rejected')

    def test_json_exports_for_extended_values(self):
        page=Path('index.html').read_text(encoding='utf8')
        self.assertIn("if(r.extended||d.language!=='python')element(root,'button','Export test cases')",page)

    def test_page_ownership(self):
        class Panels(HTMLParser):
            def __init__(self):
                super().__init__()
                self.stack=[]
                self.paths={}
            def handle_starttag(self,tag,attrs):
                key=dict(attrs).get('id')
                if key:self.paths[key]=list(self.stack)
                if tag in ('div','article','details','section'):self.stack.append(key)
            def handle_endtag(self,tag):
                if tag in ('div','article','details','section'):self.stack.pop()
        parser=Panels()
        parser.feed(Path('index.html').read_text(encoding='utf8'))
        self.assertIn('evidence',parser.paths['results'])
        self.assertIn('workspace',parser.paths['evidence'])
        self.assertNotIn('studio',parser.paths['evidence'])
        self.assertIn('agents',parser.paths['activity'])
        self.assertIn('repository',parser.paths['repo'])
        self.assertFalse(parser.stack)
