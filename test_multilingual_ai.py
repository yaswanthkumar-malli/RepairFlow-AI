import unittest
from unittest.mock import patch
from engine import process

class MultilingualAI(unittest.TestCase):
    def data(self,language):
        header='function ticket(age)' if language=='javascript' else 'public static int ticket(int age)'
        return dict(language=language,code=header+' { if (age > 18) { return 120; } return 60; }',tests=[[18,120],[17,60]],hidden=[[19,120]])
    def test_browser_candidates(self):
        for language in ('java','javascript'):
            d=self.data(language)
            r=process(dict(d,browserAI=True,proposal=d['code'].replace('>','>=')))
            self.assertTrue(r['independentPassed'])
            self.assertIn('>=',r['patch'])
    def test_hosted_candidate_and_no_hidden_disclosure(self):
        d=self.data('java')
        with patch('engine.ask',return_value={'code':d['code'].replace('>','>=')}) as model:
            r=process(dict(d,ai=True,aiConsent=True))
            self.assertTrue(r['independentPassed'])
            self.assertNotIn('19',model.call_args.args[0])
    def test_signature_rejected(self):
        d=self.data('javascript')
        with self.assertRaises(ValueError): process(dict(d,browserAI=True,proposal=d['code'].replace('ticket','other')))
    def test_missing_consent(self):
        with self.assertRaises(ValueError): process(dict(self.data('java'),ai=True))
