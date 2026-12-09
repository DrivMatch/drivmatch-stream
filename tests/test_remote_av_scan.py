import sys
import http.client
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from remote_av_scan import sample, check

class AcquisitionTests(unittest.TestCase):
    def test_master_media_segment(self):
        payload=bytes([0x47])+bytes(187)
        calls=[]
        def getter(url,limit,**kw):
            calls.append(url)
            return {
                "https://example.org/master.m3u8":b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1000\nmedia.m3u8",
                "https://example.org/media.m3u8":b"#EXTM3U\n#EXTINF:5,\nsegment.ts",
                "https://example.org/segment.ts":payload*3,
            }[url]
        self.assertEqual(sample("https://example.org/master.m3u8",getter,lambda u:u.startswith("https://example.org/")),payload*3)
        self.assertEqual(len(calls),3)
    def test_protected_and_unsupported(self):
        for tag in ("#EXT-X-KEY:METHOD=AES-128", "#EXT-X-ENDLIST"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                sample("https://example.org/a",lambda *a,**k:("#EXTM3U\n"+tag+"\n#EXTINF:5,\nx.ts").encode(),lambda u:True)
    def test_reject_external_target(self):
        with self.assertRaises(ValueError):
            sample("https://example.org/a",lambda *a,**k:b"#EXTM3U\n#EXTINF:5,\nhttp://localhost/x.ts",lambda u:u.startswith("https://example.org/"))
    def test_fragmented_mp4(self):
        data={"https://example.org/a":b'#EXTM3U\n#EXT-X-MAP:URI="init.mp4"\n#EXTINF:5,\nx.m4s',
              "https://example.org/init.mp4":b"0000ftypinit",
              "https://example.org/x.m4s":b"0000moofmedia"}
        self.assertEqual(sample("https://example.org/a",lambda url,*a,**k:data[url],lambda u:u.startswith("https://example.org/")),b"0000ftypinit0000moofmedia")
    def test_retry_until_decoded(self):
        calls=[]
        def sampler(url,offset=0):
            calls.append(offset)
            if offset==0: raise http.client.IncompleteRead(b"partial")
            return bytes([0x47])+bytes(375)
        def decoder(path):
            return {"video":{"decoded":True},"audio":{"decoded":True}}
        r=check({"id":"test","name":"Test","country":"BR","url":"https://example.org/a"},sampler,decoder)
        self.assertEqual(r["status"],"DECODED_AV")
        self.assertEqual(calls,[0,1])
        self.assertEqual(len(r["attempts"]),2)
if __name__=="__main__":unittest.main()
