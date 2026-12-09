import unittest
from materialize_review_catalog import materialize
class TestLossless(unittest.TestCase):
    def test_preserves_all_fields(self):
        rows=[{"id":"a","name":"TV HD","country":"BR","url":"https://a.example/a.m3u8"},{"id":"b","name":"TV SD","country":"BR","url":"https://a.example/b.m3u8"},{"id":"c","name":"TV","country":"PT","url":"https://b.example/c.m3u8"}]
        r=materialize(rows)
        self.assertEqual([x["signals"][0] for x in r["channels"]],rows)
        self.assertEqual([x["channel_id"] for x in r["channels"]],["a","b","c"])
        self.assertEqual(r["candidate_groups"],1)
        self.assertEqual(r["approved_merges"],0)
        self.assertEqual(r["channels"][0]["candidate_group"],r["channels"][1]["candidate_group"])
        self.assertIsNone(r["channels"][2]["candidate_group"])
if __name__=="__main__":unittest.main()
