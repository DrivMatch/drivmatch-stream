import unittest,sys
sys.path.insert(0,"scripts")
from discover_identity_candidates import discover
class TestDiscovery(unittest.TestCase):
    def test_country_and_block(self):
        o={"id":"x","name":"Example TV","code":"BR","embed":{"channelId":"UC"+"a"*22}}
        rows=[{"id":"1","name":"Example TV (1080p)","country":"BR","url":"https://example.com/a"},{"id":"2","name":"Example TV","country":"US","url":"https://example.com/b"}]
        r=discover({"entries":rows},{"free":[o]})
        self.assertEqual(r["candidate_count"],1)
        self.assertEqual(r["approved_bindings"],0)
        self.assertEqual(r["candidates"][0]["activation"],"BLOCKED")
    def test_exact_url(self):
        o={"id":"x","name":"Official","code":"BR","embed":{"channelId":"UC"+"a"*22},"identityCandidate":{"urls":["https://example.com/a"],"level":"PUBLISHER_DOMAIN"}}
        r=discover({"entries":[{"id":"1","name":"Alias","country":"BR","url":"https://example.com/a"}]},{"free":[o]})
        self.assertEqual(r["candidates"][0]["level"],"PUBLISHER_DOMAIN")
        self.assertFalse(r["candidates"][0]["reviewed"])
