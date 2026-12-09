import tempfile
import unittest
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from audiovisual_verify import verify
class DecodeTest(unittest.TestCase):
    def test_real_av(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"av.ts"
            subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","testsrc2=size=160x120:rate=10","-f","lavfi","-i","sine=frequency=440:sample_rate=44100","-t","2","-c:v","mpeg2video","-c:a","mp2","-f","mpegts",str(p)],check=True)
            r=verify(p)
            self.assertTrue(r["video"]["decoded"])
            self.assertTrue(r["audio"]["decoded"])
    def test_video_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"v.ts"
            subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","testsrc2=size=160x120:rate=10","-t","2","-c:v","mpeg2video","-f","mpegts",str(p)],check=True)
            r=verify(p)
            self.assertTrue(r["video"]["decoded"])
            self.assertFalse(r["audio"]["decoded"])
    def test_invalid_media(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bad.ts"
            p.write_bytes(b"not media"*100)
            r=verify(p)
            self.assertFalse(r["video"]["decoded"])
            self.assertFalse(r["audio"]["decoded"])
if __name__=="__main__": unittest.main()
