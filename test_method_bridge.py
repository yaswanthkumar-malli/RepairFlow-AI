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
