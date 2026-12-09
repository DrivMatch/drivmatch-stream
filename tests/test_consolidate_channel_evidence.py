import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from consolidate_channel_evidence import consolidate,group_broadcasters,index
class CatalogTests(unittest.TestCase):
    def test_verified_identity_groups_alternates(self):
        rows=[{"id":"a","country":"BR","name":"TV","url":"a"},{"id":"b","country":"BR","name":"TV HD","url":"b"}]
        m={k:{"country":"BR","broadcaster_id":"station","name":"TV","evidence":"reviewed publisher reference"} for k in ("a","b")}
        self.assertEqual(len(group_broadcasters(rows,{})),2)
        self.assertEqual(len(group_broadcasters(rows,m)),1)
        self.assertEqual(len(group_broadcasters(rows,m)[0]["signals"]),2)
        m["b"]["country"]="US"
        with self.assertRaises(ValueError):group_broadcasters(rows,m)
    def test_consolidate_recovered_and_research_separate(self):
        old='#EXTM3U\n#EXTINF:-1 tvg-country="BR",TV\nhttps://example.org/a.m3u8\n'
        key=next(iter(index(old,"historical-curated")))
        r=consolidate(old,"#EXTM3U",{"results":[{"id":key,"status":"SEGMENT_OK"}]},
            {"results":[{"id":key,"status":"DECODED_AV","video":{"decoded":True},"audio":{"decoded":True}}]},
            {"directory_research_pages":[{"id":"d","references":[{"url":"https://example.org/page"}]}]})
        self.assertEqual(r["consolidated_signals"],1)
        self.assertTrue(r["entries"][0]["av_sample_verified"])
        self.assertEqual(r["directory_references"],1)
        self.assertFalse(r["production_changed"])
    def test_unknown_recovery_rejected(self):
        with self.assertRaises(ValueError):
            consolidate("#EXTM3U","#EXTM3U",{"results":[{"id":"unknown","status":"SEGMENT_OK"}]},{"results":[]},{})
