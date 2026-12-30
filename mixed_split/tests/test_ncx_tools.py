"""The Mistral split's launch tools, without a GPU:  python3 -m pytest mixed_split/tests/test_ncx_tools.py   (or run it directly)"""
import contextlib
import copy
import http.server
import io
import json
import struct
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ncx_check_launch as chk  # noqa: E402
import ncx_golden_diff as gd  # noqa: E402
import ncx_layers as nl  # noqa: E402
import ncx_mixed_setup as mk  # noqa: E402
import ncx_writing_speed as ws  # noqa: E402

INFO = {"/hip": {"protocol": 9, "build": "a", "backend": "hip"}, "/cuda": {"protocol": 9, "build": "a", "backend": "cuda"}, "/old": {"protocol": 9, "build": "b", "backend": "cuda"}}
GOOD = {"exe": "/hip", "gpu": 0, "env": {"HSA_ENABLE_SDMA": "0"},
        "args": ["--model", "m", "--conversation-cache-mib", "0", "--front-exe", "/cuda", "--front-layers", "9", "--front-gpu", "0",
                 "--front-exe", "/hip", "--front-layers", "14", "--front-gpu", "1", "--front-arg", "--vram-gib", "--front-arg", "30"]}


class Layers(unittest.TestCase):
    def test_the_toy_model_and_its_cuts(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent / "fake_gpu"))
        import make_toy_gguf as toy
        with tempfile.TemporaryDirectory() as d:
            path = str(Path(d) / "toy.gguf")
            with mock.patch.object(sys, "argv", ["make_toy_gguf.py", path]), contextlib.redirect_stdout(io.StringIO()):
                toy.main()
            ls = nl.layers(path)
        self.assertEqual([(x["mixer"].lower(), "moe" if x["experts"] else "dense") for x in ls], toy.BLOCKS)
        gdp, dsa, experts = nl.cuts(ls)
        self.assertEqual((ls[gdp]["mixer"], ls[dsa]["mixer"], ls[experts]["experts"]), ("GDP", "DSA", True))
        self.assertEqual(len({gdp, dsa, experts}), 3)


class ServerKeepsTheWorkers(unittest.TestCase):
    """The base config setup wrote has "args_written"; the server then sorts every changed option by name."""
    BASE = {"arch": "nemochonk", "exe": "/x", "args": ["--model", "m", "--ctx", "131072"], "args_written": ["--model", "m", "--ctx", "131072"], "user_args": ["--ctx", "8192"]}

    def started(self, cfg):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "terminal"))
        from strata_control import user_args
        return user_args.merge(cfg["args"], user_args.capture(cfg))

    def test_three_cards(self):
        cfg = mk.make_config(self.BASE, [("/cuda", "0"), ("/hip", "0"), ("/hip", "1")], [14, 15], 262144, 2048, "bf16", "hip")
        self.assertEqual([(w["exe"], w["layers"], w["gpu"]) for w in chk.workers(self.started(cfg))], [("/cuda", 14, "0"), ("/hip", 15, "0")])
        self.assertEqual(chk.value(self.started(cfg), "--ctx"), "262144")
        self.assertFalse(chk.problems(cfg, lambda e: INFO.get(e, {})))
        torn = {**cfg, "args_written": self.BASE["args_written"]}
        self.assertNotEqual([w["layers"] for w in chk.workers(self.started(torn))], [14, 15])
        self.assertTrue(any("args_written" in b for b in chk.problems(torn, lambda e: INFO.get(e, {}))))


class CheckLaunch(unittest.TestCase):
    def bad(self, change) -> list[str]:
        cfg = copy.deepcopy(GOOD)
        change(cfg)
        return chk.problems(cfg, lambda e: INFO.get(e, {}))

    def arg(self, flag: str, new: str, nth: int = 0):
        def f(cfg):
            at = [i for i, a in enumerate(cfg["args"]) if a == flag][nth]
            cfg["args"][at + 1] = new
        return f

    def test_good(self):
        self.assertEqual(self.bad(lambda c: None), [])
        self.assertEqual([(w["layers"], w["gpu"], w["args"]) for w in chk.workers(GOOD["args"])], [(9, "0", []), (14, "1", ["--vram-gib", "30"])])

    def test_each_problem_is_found(self):
        for change, words in [
            (lambda c: c.pop("env"), "HSA_ENABLE_SDMA"),
            (self.arg("--conversation-cache-mib", "8192"), "--conversation-cache-mib"),
            (lambda c: c.update(exe="component:strata-nemochonk"), "absolute path"),
            (lambda c: c.update(exe="/vanilla"), "not a build with the split"),
            (self.arg("--front-exe", "/old"), "built from b"),
            (self.arg("--front-exe", "/vanilla"), "not a build with the split"),
            (self.arg("--front-layers", "0"), "no --front-layers"),
            (self.arg("--front-gpu", "0", 1), "same card (hip 0)"),
            (self.arg("--front-gpu", "0,1"), "one card number"),
            (lambda c: c["args"].extend(["--vision", "v"]), "--vision"),
            (lambda c: c.update(gpu=[0, 1]), "one card"),
            (lambda c: c.update(args=["--conversation-cache-mib", "0"]), "not a split"),
        ]:
            found = self.bad(change)
            self.assertEqual(len(found), 1, (words, found))
            self.assertIn(words, found[0])

    def test_log(self):
        log = "".join(f"[ncx] mixed split: stage {s}/3 holds layers {s}:{s + 1} of 40, 1\n" for s in range(3)) + "[ncx] mixed split: 3 stages linked, 288 MiB\n"
        self.assertEqual(chk.log_problems(GOOD, log), [])
        self.assertEqual(len(chk.log_problems(GOOD, "")), 4)


class Setup(unittest.TestCase):
    @staticmethod
    def table(card: float, per_layer: float, n: int = 10, fixed: float = 1.0) -> dict:
        return {"layers": n, "card_gib": card, "budget_gib": card,
                "ranges": {(b, e): (e - b, card - fixed - (e - b) * per_layer) for b in range(n) for e in range(b + 1, n + 1)}}

    def test_cuts(self):
        fits = mk.cuts([self.table(5, 1), self.table(9, 1)], 0.0)  # room for 4 and 8 of 10 layers
        self.assertEqual(sorted(c["layers"] for c in fits), [[2, 8], [3, 7], [4, 6]])
        self.assertEqual(fits[0]["layers"], [3, 7])
        self.assertEqual(sorted(c["layers"] for c in mk.cuts([self.table(5, 1), self.table(9, 1)], 0.35)), [[3, 7], [4, 6]])  # the server's cap on the host
        self.assertEqual(mk.cuts([self.table(3, 1), self.table(8, 1)], 0.0), [])
        self.assertEqual(mk.cuts([self.table(4, 1), self.table(4, 1), self.table(5, 1)], 0.0)[0]["layers"], [3, 3, 4])

    def test_an_even_load(self):
        """The three cards of report m0005: 14 or so layers fit the 4070, everything fits the others."""
        def card(gib, fixed):
            return {"layers": 40, "card_gib": gib, "budget_gib": gib, "ranges": {(b, e): (e - b, round(gib - fixed - (e - b) * 0.8, 3)) for b in range(40) for e in range(b + 1, 41)}}
        cards = [card(15.5, 3.2), card(31.8, 3.2), card(31.8, 4.0)]
        self.assertLess(mk.cuts(cards, 0.35)[0]["layers"][0], 8)  # by memory the small card gets little
        best = mk.cuts(cards, 0.35, [0.26, 0.4, 0.4])[0]
        self.assertEqual(best["layers"], [15, 15, 10])  # what was found by hand
        self.assertEqual(best["ms"], [3.9, 6.0, 6.0])
        room = mk.cuts(cards, 0.35, [0.26, 0.4, 0.4], keep=[4.0, 0.0, 0.0])[0]
        self.assertLessEqual(room["layers"][0], 10)
        self.assertEqual(max(room["ms"]), 7.2)
        self.assertGreaterEqual(room["spare_gib"][0], 4.0)
        self.assertEqual(mk.cuts(cards, 0.35, [0.26, 0.4, 0.4], keep=[13.0, 0.0, 0.0]), [])
        self.assertEqual(sum(mk.cuts([card(31.8, 3.2), card(31.8, 4.0)], 0.35, [0.4, 0.4])[0]["layers"]), 40)

    def test_measured_times(self):
        def start(a, b, waits, own, n):
            return (f"[ncx] mixed split: stage 0/3 started (PID 11, card 0, {a} layers)\n[ncx] mixed split: stage 1/3 started (PID 12, card 0, {b} layers)\n"
                    f"[ncx] mixed split: stage 0/3 holds layers 0:{a} of 40, 9 of 28 expert layers (9.00 GiB of experts)\n"
                    f"[ncx] mixed split: stage 2/3 holds layers {a + b}:40 of 40, 8 of 28 expert layers (9.00 GiB of experts)\n"
                    f"[split] stage 2: 7 prompt chunks of 1470.0 rows, each: stage 0 228.000 ms, stage 1 205.000 ms, host with drafting 103.000 ms\n"
                    f"[split] stage 2: {n} windows of 4.0 rows, each: stage 0 {waits[0]:.3f} ms, stage 1 {waits[1]:.3f} ms, host with drafting {own:.3f} ms\n")
        log = start(3, 18, (9, 9), 9, 900) + start(15, 15, (3.6, 6.0), 6.5, 300)
        self.assertEqual(mk.measured_layer_ms(log, 3), [0.24, 0.4, 0.45])  # only the last start counts
        for bad, stages in ((log, 2), (start(15, 15, (3.6, 6.0), 6.5, 20), 3), ("nothing", 3), (start(15, 15, (3.6, 6.0), 1.5, 300), 3)):
            with self.assertRaises(ValueError):
                mk.measured_layer_ms(bad, stages)

    def test_pictures(self):
        with tempfile.NamedTemporaryFile() as f:
            cfg = mk.make_config({"arch": "nemochonk", "args": ["--model", "/m"]}, [("/cuda", "0"), ("/hip", "0")], [9], 131072, 2048, "bf16", "hip", f.name)
            can = {k: {**v, "images": True} for k, v in INFO.items()}
            self.assertEqual(chk.problems(cfg, lambda e: can.get(e, {})), [])
            self.assertTrue(any("reads no pictures" in b for b in chk.problems(cfg, lambda e: INFO.get(e, {}))))
            self.assertTrue(any("must be" in b for b in chk.problems({**cfg, "nemochonk_vision_device": "tpu"}, lambda e: can.get(e, {}))))
            self.addCleanup(setattr, mk, "split_info", mk.split_info)
            mk.split_info = lambda exe: {"backend": exe.strip("/")}
            own = mk.make_config({"arch": "nemochonk", "args": ["--model", "/m"]}, [("/cuda", "0"), ("/hip", "0")], [9], 131072, 2048, "bf16", "hip", f.name, "/cuda:0", 30)
            self.assertEqual(own["args"][-6:], ["--vision-exe", "/cuda", "--vision-gpu", "0", "--vision-idle", "30"])
            self.assertEqual(own["nemochonk_vision_device"], "cpu")  # nothing of it on the host's card
            self.assertEqual(own["env"]["NCX_R4_EXPERTS"], "0")  # the helper shares the card of the NVIDIA stage
            self.assertNotIn("NCX_R4_EXPERTS", cfg["env"])
            beside_amd = mk.make_config({"arch": "nemochonk", "args": ["--model", "/m"]}, [("/cuda", "0"), ("/hip", "0")], [9], 131072, 2048, "bf16", "hip", f.name, "/hip:0")
            self.assertNotIn("NCX_R4_EXPERTS", beside_amd["env"])
            self.assertTrue(any("picture helper" in b for b in chk.problems(own, lambda e: can.get(e, {}))))
            can = {k: {**v, "picture_helper": True} for k, v in can.items()}
            self.assertEqual(chk.problems(own, lambda e: can.get(e, {})), [])
            on_cpu = mk.make_config({"arch": "nemochonk", "args": ["--model", "/m"]}, [("/cuda", "0"), ("/hip", "0")], [9], 131072, 2048, "bf16", "hip", f.name, "/hip:cpu")
            self.assertEqual(on_cpu["args"][-6:], ["--vision-exe", "/hip", "--vision-gpu", "cpu", "--vision-idle", "60"])
            self.assertEqual((on_cpu["nemochonk_vision_ram_gib"], "NCX_R4_EXPERTS" in on_cpu["env"]), (2.0, False))
            self.assertTrue(any("picture helper" in b for b in chk.problems(on_cpu, lambda e: can.get(e, {}))))  # the build of report m0009 cannot
            newer = {k: {**v, "picture_helper_cpu": True} for k, v in can.items()}
            self.assertEqual(chk.problems(on_cpu, lambda e: newer.get(e, {})), [])
            sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "terminal"))
            from serve import server
            started = server.engine_args({**own, "args": ["--model", "/m/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_XXS.gguf", *own["args"][2:]]}, "/hip")
            self.assertEqual(chk.value(started, "--vision"), f.name)  # the real server passes everything on
            self.assertEqual((chk.value(started, "--vision-exe"), chk.value(started, "--vision-gpu")), ("/cuda", "0"))
        self.assertTrue(any("is not there" in b for b in chk.problems(cfg, lambda e: can.get(e, {}))))

    def test_config(self):
        base = {"arch": "nemochonk", "exe": "component:strata-nemochonk", "gpu": [0, 1], "nemochonk_dmtp5": "/d", "nemochonk_vision": "/v", "nemochonk_vision_device": "gpu", "env": {"A": "1"},
                "args": ["--model", "/m", "--ctx", "8192", "--peer-auto", "--vision", "/v", "--kv", "q8_0", "--ram-gib", "20", "--spec", "1"]}
        kept = copy.deepcopy(base)
        cfg = mk.make_config(base, [("/cuda", "0"), ("/hip", "1")], [9], 131072, 2048, "bf16", "hip")
        self.assertEqual(base, kept)
        self.assertEqual(chk.problems(cfg, lambda e: INFO.get(e, {})), [])
        self.assertEqual(cfg["args"], ["--model", "/m", "--spec", "1", "--ctx", "131072", "--tmax", "2048", "--kv", "bf16", "--conversation-cache-mib", "0",
                                       "--front-exe", "/cuda", "--front-layers", "9", "--front-gpu", "0"])
        self.assertEqual((cfg["exe"], cfg["gpu"], cfg["backend"], cfg["env"]), ("/hip", 1, "hip", {"A": "1", "HSA_ENABLE_SDMA": "0"}))
        self.assertIn("nemochonk_dmtp5", cfg)
        self.assertFalse([k for k in cfg if "vision" in k])


class GoldenDiff(unittest.TestCase):
    def test_differences(self):
        def write(d: str, first: list[float], shift: float) -> Path:
            """100 positions; `first`: the best token's logit at position 0, everything moved by `shift` from position 1 on."""
            rows = b"".join(gd.POS.pack(12.0, *range(64), *[(first[i] if p == 0 and i < 2 else 10.0 - i * 0.25 + (shift if p and i == 3 else 0)) for i in range(64)], *[0.0] * 64) for p in range(100))
            (Path(d) / "p.bin").write_bytes(struct.pack("<i", 100) + rows)
            return Path(d)
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b, tempfile.TemporaryDirectory() as c:
            ref = write(a, [10.0, 9.75], 0)
            self.assertEqual({k: gd.compare(ref, write(b, [10.0, 9.75], 0))[k] for k in ("same", "max")}, {"same": 1.0, "max": 0.0})
            r = gd.compare(ref, write(c, [10.0, 10.5], 0.01))
            self.assertAlmostEqual(r["same"], 0.99)
            self.assertAlmostEqual(r["max"], 0.75, places=5)
            self.assertEqual(r["median"], 0.0)


class WritingSpeed(unittest.TestCase):
    def test_a_run_against_a_stand_in(self):
        """100 tokens in 40 windows of 15 ms at temperature 0, in 50 at temperature 1; the lines are the engine's."""
        with tempfile.TemporaryDirectory() as d:
            log, seen = Path(d) / "e.log", []
            log.write_text("[ncx] serve: speculative decode on (experts in VRAM 100%, expected hit mass 100%)\n")

            class Server(http.server.BaseHTTPRequestHandler):
                def log_message(self, *_):
                    pass

                def do_POST(self):
                    q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                    n, w = len(q["messages"][0]["content"]) // 4, 50 if q["temperature"] else 40
                    seen.append((n, q["temperature"], q["seed"]))
                    with open(log, "a") as f:
                        f.write(f"[ncx] MTP_STATS used=30 accepted=60 drafted=90 cycles={w} emitted=100\n"
                                f"[split] stage 2: {w} windows of 3.2 rows, each: stage 0 3.430 ms, stage 1 6.210 ms, host with drafting 5.360 ms\n[split] commits: 0.020 ms per window, inside the host's share\n")
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(("data: " + json.dumps({"choices": [{"delta": {"content": "x"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": n},
                                      "timings": {"predicted_n": 100, "predicted_ms": 15 * w, "draft_n": 90, "draft_n_accepted": 60, "prompt_n": n, "prompt_ms": 10}}) + "\n\ndata: [DONE]\n").encode())

            srv = http.server.HTTPServer(("127.0.0.1", 0), Server)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            said = io.StringIO()
            with mock.patch.object(sys, "argv", ["x", "run", str(Path(d) / "o.json"), "--url", f"http://127.0.0.1:{srv.server_port}", "--log", str(log), "--sizes", "1000,20000"]), contextlib.redirect_stdout(said):
                ws.main()
            srv.shutdown()
            srv.server_close()
            self.assertEqual([s[1:] for s in seen[1:]], [(0, 1), (1, 1), (0, 2), (1, 2)] * 2)
            self.assertAlmostEqual(seen[-1][0], 20000, delta=200)  # the length is right after the first answer
            rows = [ln for ln in said.getvalue().splitlines() if ln.startswith("| ") and ln[2].isdigit()]
            self.assertEqual(len(rows), 4)
            self.assertIn("| 0 | 166.7 (166.7, 166.7) | 2.50 | 15.00 | 67% | 3.2 | 3.43 / 6.21 / 5.36 |", rows[2])
            self.assertIn("| 1 | 133.3 (133.3, 133.3) | 2.00 | 15.00 |", rows[3])
            old = ws.old_log(str(log))
            self.assertIn("speculative decode on", old)
            self.assertIn("9 requests with drafts: 900 tokens in 400 windows, 2.25 per window; 67% of the drafts accepted", old)


if __name__ == "__main__":
    unittest.main()
