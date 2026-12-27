import unittest
from unittest.mock import patch, Mock
import base64
from projects import scan
from test_phase import archive
from release_gate import publish,native
from engine import process

OLD='def f(n): return n>5'
NEW='def f(n): return n>=5'
HEAD={'object':{'sha':'abc'}}
BLOB=dict(type='file',path='f.py',encoding='base64',sha='blob',
          content=base64.b64encode(OLD.encode()).decode())

class Release(unittest.TestCase):
    def test_import_alias(self):
        files={'one.py':OLD,'two.py':OLD,'a.py':'from one import f as g\ndef h(n): return g(n)',
               'b.py':'import a as dep\ndef j(n): return dep.h(n)'}
        a,b=scan(archive(files))[:2]
        self.assertEqual(a['impact'][-1]['path'],['b.py / j','a.py / h','one.py / f'])
        self.assertFalse(b['impact'])

    def test_preservation(self):
        r=process(dict(code=OLD,tests=[[4,False],[5,True],[6,True]],hidden=[[7,True]]))
        self.assertEqual(len(r['regression']),r['attempts'])
        self.assertEqual(r['regression'][-1]['preserved'],2)

    @patch('release_gate.subprocess.run')
    def test_native(self,run):
        run.return_value.stdout='False\n'
        with self.assertRaises(ValueError):native(NEW,[[5,True]],'sha256:'+'a'*64)
        args=run.call_args.args[0]
        for flag in ('--runtime=runsc','--network=none','--read-only','--pull=never'):
            self.assertIn(flag,args)
        run.side_effect=FileNotFoundError
        with self.assertRaises(FileNotFoundError):native(NEW,[[5,True]],'sha256:'+'a'*64)

    @patch('builtins.print')
    @patch('release_gate.api')
    def test_pr(self,api,_):
        api.side_effect=[HEAD,BLOB]
        with patch('builtins.input',return_value='yes'):
            publish('owner/repo','f.py','main',OLD,NEW,True)
        self.assertEqual(api.call_count,2)
        api.side_effect=[HEAD,BLOB,HEAD,{}, {}, {'html_url':'draft'}]
        with patch('builtins.input',side_effect=lambda prompt:prompt[5:26]):
            publish('owner/repo','f.py','main',OLD,NEW,True)
        self.assertTrue(api.call_args.args[1]['draft'])
