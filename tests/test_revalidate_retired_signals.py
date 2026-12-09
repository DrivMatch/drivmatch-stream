import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from revalidate_retired_signals import reconcile,run
class ReconcileTests(unittest.TestCase):
    def test_metadata_change_is_not_missing(self):
        a='#EXTM3U\n#EXTINF:-1 tvg-country="BR",Old name\nhttps://example.org/a.m3u8\n'
        b=a.replace("Old name","New name")
        counts,rows=reconcile(a,b)
        self.assertEqual(counts["missing_signals"],0)
        self.assertEqual(rows,[])
    def test_missing_signal_rechecked(self):
        a='#EXTM3U\n#EXTINF:-1 tvg-country="BR",Channel\nhttps://example.org/a.m3u8\n'
        result=run(a,"#EXTM3U",probe=lambda row:(row["id"],True))
        self.assertEqual(result["tested"],1)
        self.assertEqual(result["recovered"],1)
