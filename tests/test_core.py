import json
import platform
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from changejournal.core import normalize, compare, render, load, save_new, capture_windows, SECTIONS
ROOT = Path(__file__).resolve().parents[1]
def fixture(rows, t="2026-01-01T01:00:00+00:00", status="ok"):
    return normalize({"software":{"status":status,"rows":rows}}, collected_at=t, source="fixture")
class TestChangeJournal(unittest.TestCase):
    def test_examples(self):
        diff=compare(load(ROOT/"examples/before.json"),load(ROOT/"examples/after.json"))
        self.assertEqual(len(diff["changes"]),7)
        self.assertIn("Example Display Driver", render(diff))
        self.assertIn("драйвер", render(diff,"ru").lower())
    def test_no_diff(self):
        self.assertEqual(compare(fixture([]),fixture([]))["changes"],[])
    def test_change_add_remove(self):
        a=fixture([{"id":"1","name":"A","version":"1"},{"id":"2","name":"B"}])
        b=fixture([{"id":"1","name":"A","version":"2"},{"id":"3","name":"C"}],"2026-01-02T01:00:00+00:00")
        d=compare(a,b)
        self.assertEqual({x["kind"] for x in d["changes"]},{"added","removed","changed"})
        self.assertEqual(d["changes"][0]["fields"]["version"],{"before":"1","after":"2"})
    def test_skipped_not_removed(self):
        d=compare(fixture([{"id":"1","name":"A"}]),fixture([],status="unavailable"))
        self.assertEqual(d["changes"],[])
        self.assertIn("software",[x["category"] for x in d["skipped"]])
    def test_privacy_allowlist(self):
        a=fixture([{"id":"1","name":"A","token":"secret","password":"hidden","path":"not exported"}])
        out=json.dumps(a)
        for word in ("secret","hidden","not exported"):
            self.assertNotIn(word,out)
    def test_dupe_conflict(self):
        with self.assertRaises(ValueError):
            fixture([{"id":"1","name":"A"},{"id":"1","name":"B"}])
    def test_older_current(self):
        with self.assertRaises(ValueError):
            compare(fixture([],"2026-02-01T01:00:00+00:00"),fixture([]))
    def test_wrong_schema(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"bad.json"
            p.write_text("{}")
            with self.assertRaises(ValueError):
                load(p)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"snapshot.json"
            save_new(fixture([]),p)
            orig=p.read_bytes()
            with self.assertRaises(FileExistsError): save_new(fixture([]),p)
            self.assertEqual(orig,p.read_bytes())
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"snapshot.json"
            f=fixture([{"id":"i","name":"Пример"}])
            save_new(f,p)
            self.assertEqual(load(p), f)
    def test_cli(self):
        r=subprocess.run([sys.executable,"-m","changejournal","compare","examples/before.json","examples/after.json","--json"],cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(len(json.loads(r.stdout)["changes"]),7)
    def test_source_mismatch(self):
        a=fixture([])
        b=fixture([])
        b["source"]="windows"
        with self.assertRaises(ValueError): compare(a,b)
    @unittest.skipUnless(platform.system()=="Windows","Windows live inventory required")
    def test_windows_live_capture(self):
        captured=capture_windows()
        self.assertEqual(captured["source"],"windows")
        self.assertEqual(set(captured["sections"]),set(SECTIONS))
        self.assertEqual(captured["sections"]["os"]["status"],"ok")
        self.assertTrue(captured["sections"]["os"]["rows"])
        self.assertTrue(any(x["status"]=="ok" for x in captured["sections"].values()))
    def test_bad_field(self):
        with self.assertRaises(ValueError): fixture([{"id":"1","name":["not scalar"]}])
    def test_cli_missing(self):
        r=subprocess.run([sys.executable,"-m","changejournal","compare","missing.json","missing2.json"],cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(r.returncode,1)
if __name__=="__main__":
    unittest.main()
