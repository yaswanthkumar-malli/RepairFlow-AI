import json
import unittest
from pathlib import Path
from engine import process
from projects import scan
from test_phase import archive

METHODS=json.loads(Path('method_examples.json').read_text())
SAMPLES=json.loads(Path('algorithm_examples.json').read_text())

class MethodTests(unittest.TestCase):
    def test_method_examples(self):
        for methods,case in zip(METHODS,[['cart',None,None,[[3,4,12],[10,0,0]],[[5,6,30]]],*SAMPLES]):
            for language,code in methods.items():
                with self.subTest(language=language,example=case[0]):
                    data=dict(language=language,code=code,tests=case[3],hidden=case[4])
                    original=process(dict(data,preview=True))
                    self.assertTrue(any(not row['ok'] for row in original['before']))
                    result=process(data)
                    self.assertEqual(result.get('decision'),'passed')
                    self.assertEqual(result['patch'].partition('{')[0],code.partition('{')[0])
                    self.assertTrue(process(dict(data,browserAI=True,proposal=result['patch']))['independentPassed'])
                    again=process(dict(data,code=result['patch']))
                    self.assertTrue(all(x['ok'] for x in again['before']+again['checks']))

    def test_division(self):
        for lang,code,answer in [('java','int f(int x){return x / 2;}',-1),
            ('javascript','function f(x){return x / 2;}',-1.5)]:
            self.assertTrue(process(dict(language=lang,code=code,tests=[[-3,answer]]))['before'][0]['ok'])

    def test_archive_methods(self):
        files={'Demo.java':'class Demo {\n'+'\n'.join(x['java'] for x in METHODS)+'\n}',
               'demo.js':'\n'.join(x['javascript'] for x in METHODS)}
        result=scan(archive(files))
        self.assertEqual(len(result),14)

    def test_invalid_calls(self):
        for body in ['return system(x);','return x.constructor();','return eval(x);']:
            with self.assertRaises(ValueError):
                process(dict(language='javascript',code='function f(x){'+body+'}',tests=[[1,2]]))

    def test_verify_hidden(self):
        for language,code in METHODS[-1].items():
            data=dict(language=language,code=code,tests=[[3,2,2.5],[4,2,3]])
            good=process(dict(data,hidden=[[6,4,5]]))
            bad=process(dict(data,hidden=[[6,4,99]]))
            self.assertEqual(good['decision'],'passed')
            self.assertEqual(bad['decision'],'rejected')
            self.assertEqual(good['patch'],bad['patch'])

    def test_local_authenticated_workflow(self):
        import os
        import runpy
        from unittest.mock import patch,AsyncMock
        from fastapi.testclient import TestClient
        origin='https://repairflow-workbench.vercel.app'
        env={'REPAIRFLOW_SESSION_SECRET':'x'*48,'GOOGLE_CLIENT_ID':'test','GOOGLE_CLIENT_SECRET':'test','REPAIRFLOW_ORIGIN':origin}
        with patch.dict(os.environ,env,clear=True),patch('authentication.OAuth.create_client') as provider:
            api=runpy.run_path('app.py')['app']
            provider.return_value.authorize_access_token=AsyncMock(return_value={'userinfo':{'iss':'google','sub':'fixture'}})
            with TestClient(api,base_url=origin,headers={'origin':origin}) as client:
                self.assertNotIn('methodExamples',client.get('/').text)
                self.assertEqual(client.post('/run').status_code,401)
                self.assertEqual(client.get('/auth/callback/google',follow_redirects=False).status_code,307)
                html=client.get('/').text
                self.assertIn('Draft behavior and tests',html)
                self.assertIn('int[] fibonacci',html)
                self.assertIn('function fibonacci',html)
                for methods,case in zip(METHODS[1:],SAMPLES):
                    for language,code in [('python',case[1]),*methods.items()]:
                        data=dict(language=language,code=code,spec=case[2],tests=case[3],hidden=case[4])
                        preview=client.post('/run',json=dict(data,preview=True)).json()
                        self.assertTrue(any(not r['ok'] for r in preview['before']))
                        report=client.post('/run',json=data).json()
                        self.assertEqual(report['decision'],'passed')
                        token=client.post('/snapshot',json=data).json()
                        self.assertEqual(client.post('/restore',json=token).json(),data)
                client.post('/auth/logout')
                self.assertEqual(client.post('/run',json=data).status_code,401)

    def test_repository_test_discovery(self):
        from suite import replay
        files={'Calc.java':METHODS[0]['java'],'calc.js':METHODS[0]['javascript'],
               'CalcTest.java':'assertEquals(12, Calc.total(3,4));\nassertEquals(0, Calc.total(3,0));\nassertEquals(6, Calc.total(2,3));',
               'calc.test.js':'assert.strictEqual(total(3,4),12);\nassert.strictEqual(total(2,0),0);\nassert.strictEqual(total(4,4),16);'}
        items=scan(archive(files))
        self.assertEqual(len(items),2)
        entries=[dict(item,rows=[t['row'] for t in item['assertions']]) for item in items]
        self.assertEqual([len(x['rows']) for x in entries],[3,3])
        result=replay(entries)
        self.assertTrue(result['passed'])
        self.assertEqual({x['language'] for x in result['changes']},{'java','javascript'})
