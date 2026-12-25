import unittest
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from authentication import install
from engine import process

class AccessLanguages(unittest.TestCase):
    def test_languages(self):
        for language,header in [('java','public static int ticket(int age)'),('javascript','function ticket(age)')]:
            result=process(dict(language=language,code=header+' { if (age > 18) { return 120; } return 60; }',tests=[[18,120],[17,60]],hidden=[[19,120]]))
            self.assertIn('>=',result['patch'])
            self.assertTrue(all(x['ok'] for x in result['checks']))
    def test_reject_calls(self):
        with self.assertRaises(ValueError):
            process(dict(language='javascript',code='function f(x) { return fetch(x); }',tests=[[1,1]]))
    def test_configured_requires_session(self):
        with patch.dict('os.environ',{'REPAIRFLOW_SESSION_SECRET':'x'*48,'GOOGLE_CLIENT_ID':'test','GOOGLE_CLIENT_SECRET':'test'},clear=True):
            app=FastAPI(); install(app)
            client=TestClient(app)
            self.assertEqual(client.post('/run').status_code,401)
            self.assertEqual(client.get('/auth/callback/google?state=invalid').status_code,401)
            self.assertFalse(client.get('/auth/session').json()['authenticated'])
    def test_pending(self):
        with patch.dict('os.environ',{},clear=True):
            app=FastAPI(); install(app); client=TestClient(app)
            self.assertEqual(client.post('/run').status_code,503)
            self.assertEqual(client.get('/auth/login/google').status_code,503)
