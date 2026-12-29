"""card_cooling.py against a fake /sys tree and a stand-in encoder that heats the fake card."""
import json, os, stat, struct, subprocess, sys, tempfile, unittest
from pathlib import Path
TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')
sys.path.insert(0, TOOLS)
import card_cooling as cc  # noqa: E402

WORKER = r'''#!/usr/bin/env python3
import os, socket, struct, sys, time
from pathlib import Path
H = struct.Struct("<IIiidQ")
card = int(os.environ["HIP_VISIBLE_DEVICES"])
assert os.environ["HSA_ENABLE_SDMA"] == "0" and sys.argv[1] == "vision-worker"
dev = Path(os.environ["FAKE_SYS"]) / "class/drm" / f"card{card + 1}" / "device"
hw = dev / "hwmon/hwmon3"
peak, gap, bits = [(88, 20, 1 << 1 | 1 << 36), (int(os.environ.get("FAKE_PEAK", "109")), 34, 1 << 1 | 1 << 36)][card]
def put(hot, vram, b):
    for f, v in (("temp1_input", int(hot - gap) * 1000), ("temp2_input", int(hot) * 1000), ("temp3_input", 80000), ("fan1_input", int(hot * 30)), ("power1_average", 290000000)):
        (hw / f).write_text(str(v))
    (dev / "mem_info_vram_used").write_text(str(vram << 20))
    m = bytearray(120); struct.pack_into("<HBB", m, 0, 120, 1, 3); struct.pack_into("<Q", m, 112, b); (dev / "gpu_metrics").write_bytes(m)
s = socket.socket(fileno=3)
put(40, 24000, 0)
s.sendall(H.pack(0x4E435831, 0, 0, 0, 0.0, 0))
t0 = time.time()
while True:
    d = b""
    while len(d) < H.size:
        k = s.recv(H.size - len(d))
        if not k: put(40, 20000, 0); sys.exit(0)
        d += k
    _, _, h, w, _, n = H.unpack(d)
    assert n == h * w * 12 and h % 28 == 0 and w % 28 == 0
    while n: n -= len(s.recv(min(n, 1 << 20)))
    time.sleep(0.1)
    f = min(1, (time.time() - t0) / 2)
    put(40 + (peak - 40) * f, 24000, bits if f == 1 else 1 << 1)
    s.sendall(H.pack(0x4E435831, 0, h // 28, w // 28, 0.1, 8) + b"12345678")
'''


def tree(root):
    for n, bus in ((1, "0000:03:00.0"), (2, "0000:07:00.0")):
        real = root / "devices" / bus
        hw = real / "hwmon" / "hwmon3"
        hw.mkdir(parents=True)
        (root / "class/drm" / f"card{n}").mkdir(parents=True)
        os.symlink(real, root / "class/drm" / f"card{n}" / "device")
        (real / "vendor").write_text("0x1002\n")
        (real / "mem_info_vram_used").write_text(str(20000 << 20))
        for i, (lab, crit) in enumerate((("edge", 100), ("junction", 110), ("mem", 108)), 1):
            (hw / f"temp{i}_label").write_text(lab)
            (hw / f"temp{i}_input").write_text("40000")
            (hw / f"temp{i}_crit").write_text(str(crit * 1000))
        for f, v in (("power1_average", 20000000), ("power1_cap", 300000000), ("fan1_input", 900), ("pwm1", 50), ("freq1_input", 2400000000)):
            (hw / f).write_text(str(v))
        (hw / "freq1_label").write_text("sclk")


class Cooling(unittest.TestCase):
    def run_it(self, minutes, **env):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            tree(d / "sys")
            exe = d / "worker"
            exe.write_text(WORKER)
            exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
            (d / "v").write_text("x")
            p = subprocess.run([sys.executable, os.path.join(TOOLS, "card_cooling.py"), "--exe", str(exe), "--vision", str(d / "v"), "--sys", str(d / "sys"), "--minutes", str(minutes),
                                "--cool-minutes", "0.03", "--room", "21", "--out", str(d / "out")], env={**os.environ, "FAKE_SYS": str(d / "sys"), **env}, capture_output=True, text=True, timeout=90)
            self.assertEqual(p.returncode, 0, p.stderr)
            keep = os.environ.get("KEEP")
            if keep:
                Path(keep).write_text((d / "out/report.html").read_text())
            res, md = (d / "out/result.json").read_text(), (d / "out/report.md").read_text()
            subprocess.run([sys.executable, os.path.join(TOOLS, "card_cooling.py"), "--again", str(d / "out")], check=True, capture_output=True, timeout=30)
            new, old = json.loads((d / "out/result.json").read_text()), json.loads(res)
            self.assertEqual([r["card"] for r in new["runs"]], [r["card"] for r in old["runs"]])
            for k in ("hot_max", "pictures", "s_last", "ended", "watt_limit"):
                self.assertEqual([r[k] for r in new["runs"]], [r[k] for r in old["runs"]], k)
            return old["runs"], md, p.stdout

    def test_two_cards(self):
        runs, md, said = self.run_it(0.25)
        a, b = runs
        self.assertIn("03:00.0", a["card"])
        self.assertIn("07:00.0", b["card"])
        self.assertEqual((a["hot_max"], b["hot_max"], a["ended"], b["ended"]), (88, 109, "time", "time"))
        self.assertAlmostEqual(a["gap"], 20, delta=2)  # the tool may read while the stand-in writes
        self.assertAlmostEqual(b["gap"], 34, delta=2)
        self.assertEqual((a["hot_limit"], a["watt_limit"]), (110, 300))
        self.assertRegex(said, r"R9700 1 .*: not slowed down by heat: it kept 97% of its power limit, 22 ")
        self.assertRegex(md, r"R9700 2 .*: slowed down by heat in \d")
        self.assertGreater(a["pictures"], 20)

    def test_too_hot_ends_the_load(self):
        runs, _, _ = self.run_it(0.2, FAKE_PEAK="114")
        self.assertEqual((runs[0]["ended"], runs[1]["ended"], runs[1]["hot_max"]), ("time", "hotspot limit", 114))

    def test_reasons(self):
        with tempfile.TemporaryDirectory() as d:
            m = bytearray(120)
            struct.pack_into("<HBB", m, 0, 120, 1, 3)
            for bits, want in ((0, []), (1 << 36 | 1 << 0, ["power", "temperature (hotspot)"]), (1 << 16, ["current"]), (2**64 - 1, None)):
                struct.pack_into("<Q", m, 112, bits)
                Path(d, "gpu_metrics").write_bytes(m)
                self.assertEqual(cc.throttle(Path(d)), want)
            m[3] = 1
            Path(d, "gpu_metrics").write_bytes(m)
            self.assertIsNone(cc.throttle(Path(d)))


if __name__ == "__main__":
    unittest.main()
