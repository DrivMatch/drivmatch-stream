import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from global_channel_discovery import extract_directory_references
class DirectoryTest(unittest.TestCase):
    def test_reference_only(self):
        page=b'<a href="/canais/news">News TV</a><a href="/canais/news">Duplicate</a><a href="https://other.example.org/canais/x">External</a><a href="/tv/test.m3u8">Media</a>'
        rows=extract_directory_references(page,"https://example.org/canais")
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["name"],"News TV")
        self.assertEqual(rows[0]["state"],"REVIEW_REQUIRED_NOT_PLAYABLE")
