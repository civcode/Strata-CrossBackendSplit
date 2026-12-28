"""The Mistral split's launch tools, without a GPU:  python3 -m pytest mixed_split/tests/test_ncx_tools.py   (or run it directly)"""
import contextlib
import copy
import io
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ncx_check_launch as chk  # noqa: E402
import ncx_golden_diff as gd  # noqa: E402
import ncx_layers as nl  # noqa: E402
import ncx_mixed_setup as mk  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
