import io,json,unittest,zipfile,threading,tempfile
from pathlib import Path
from unittest.mock import patch
import urllib.request
import local_server as app,engine,projects

sample=dict(code=Path('examples/tickets.py').read_text(),tests=[[17,60],[18,120],[26,120]],hidden=[[19,120],[9,60]])

class RepairTests(unittest.TestCase):
    def test_teaching_dataset(self):
        from benchmark import evaluate
        rows=list(evaluate())
        self.assertEqual(len(rows),10)
        self.assertTrue(all(any(not c['ok'] for c in item['before']) for item in rows))
        self.assertEqual(rows[2]['status'],'rejected')

    def test_browser_candidate(self):
        r=engine.process(dict(sample,browserAI=True,proposal=sample['code'].replace('>', '>=')))
        self.assertTrue(all(v['ok'] for v in r['checks']))
        self.assertIsNotNone(r['patch'])

    def test_block_browser_signature_change(self):
        with self.assertRaises(ValueError):
            engine.process(dict(sample,browserAI=True,proposal='def changed(age): return 60'))

    def test_preview_only(self):
        r=engine.process(dict(sample,preview=True))
        self.assertEqual(r['attempts'],0)
        self.assertFalse(r['checks'])

    def test_boundary(self):
        r=engine.process(sample)
        self.assertIn('>=',r['patch'])
        self.assertTrue(all(x['ok'] for x in r['after']+r['checks']))
        self.assertFalse(r['before'][1]['ok'])

    def test_no_change(self):
        self.assertIsNone(engine.process(dict(sample,code=sample['code'].replace('>', '>=')))['patch'])

    def test_false_fix(self):
        r=engine.process(dict(code='def fee(n): return n>5',tests=[[5,True],[3,False]],hidden=[[6,False]]))
        self.assertFalse(r['checks'][0]['ok'])

    def test_blocked(self):
        for s in ['print(1)','def f(a):return open(a)','def f(a):return a.x','def f(a):return a**a']:
            with self.assertRaises(ValueError):engine.parse(s)

    def test_duplicate(self):
        with self.assertRaises(ValueError):engine.process(dict(sample,hidden=[[18,120]]))

    def test_arithmetic(self):
        r=engine.process(dict(code='def f(x,y):return x+y',tests=[[3,4,12],[10,0,0]]))
        self.assertIn('*',r['patch'])

    def test_zero(self):
        r=engine.process(dict(code='def f(x):return 3//x',tests=[[0,3],[2,5]]))
        self.assertEqual(r['before'][0]['actual'],'ZeroDivisionError')

    @patch('engine.ask')
    def test_model_retry(self,ask):
        ask.side_effect=[{'code':'def ticket(age):return 60'},{'code':sample['code'].replace('>', '>=')}]
        r=engine.process(dict(sample,ai=True))
        self.assertEqual(r['attempts'],2)
        self.assertNotIn('[19, 120]',str(ask.call_args_list))
        self.assertTrue(r['checks'][0]['ok'])

    @patch('engine.ask',return_value={'cases':sample['tests']})
    def test_draft(self,ask):
        self.assertEqual(engine.process(dict(sample,action='generate'))['cases'],sample['tests'])

    def test_archive(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:z.writestr('a.py',sample['code'])
        self.assertIn('ticket',projects.scan(b.getvalue())[0]['label'])

    def test_web(self):
        server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        url='http://127.0.0.1:'+str(server.server_port)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        def call(path):
            req=urllib.request.Request(url+path,json.dumps(sample).encode(),{'Origin':url,'Content-Type':'application/json'})
            with urllib.request.urlopen(req) as r:return json.load(r)
        try:
            with tempfile.TemporaryDirectory() as tmp,patch.object(app,'ROOT',Path(tmp)),patch.object(app,'URL',url):
                self.assertIn('>=',call('/run')['patch'])
                self.assertEqual(len(call('/history')),1)
                call('/clear')
                self.assertEqual(call('/history'),[])
        finally:
            server.shutdown()
            server.server_close()
