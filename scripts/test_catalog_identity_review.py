import unittest
from catalog_identity_review import review
class TestIdentity(unittest.TestCase):
    def test_country_and_resolution(self):
        r=review([{"id":"a","country":"BR","name":"TV X HD"},{"id":"b","country":"BR","name":"TV X (720p)"},{"id":"c","country":"PT","name":"TV X"},{"id":"d","country":"BR","name":"TV X 2"}])
        self.assertEqual(r["candidate_groups"],1)
        self.assertEqual(r["candidate_signals"],2)
        self.assertEqual(r["approved_merges"],0)
    def test_non_latin(self):
        r=review([{"id":"a","country":"JP","name":"日本"},{"id":"b","country":"JP","name":"東京"}])
        self.assertEqual(r["candidate_groups"],0)
if __name__=="__main__": unittest.main()
