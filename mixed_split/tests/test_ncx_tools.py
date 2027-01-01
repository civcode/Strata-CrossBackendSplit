"""The Mistral split's launch tools, without a GPU:  python3 -m pytest mixed_split/tests/test_ncx_tools.py   (or run it directly)"""
import contextlib
import copy
import http.server
import io
import json
import os
import random
import shutil
import sqlite3
import struct
import subprocess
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
import ncx_profile as prof  # noqa: E402
import ncx_profile_run as prun  # noqa: E402
import ncx_decode_speed as ws  # noqa: E402

INFO = {"/hip": {"protocol": 9, "build": "a", "backend": "hip"}, "/cuda": {"protocol": 9, "build": "a", "backend": "cuda"}, "/old": {"protocol": 9, "build": "b", "backend": "cuda"}}
GOOD = {"exe": "/hip", "gpu": 0, "env": {"HSA_ENABLE_SDMA": "0"},
        "args": ["--model", "/m/NemoChonk-GSQ-RCO.gguf", "--conversation-cache-mib", "0", "--front-exe", "/cuda", "--front-layers", "9", "--front-gpu", "0",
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
    BASE = {"arch": "nemochonk", "exe": "/x", "args": ["--model", "/m/NemoChonk-GSQ-RCO.gguf", "--ctx", "131072"], "args_written": ["--model", "/m/NemoChonk-GSQ-RCO.gguf", "--ctx", "131072"], "user_args": ["--ctx", "8192"]}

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

    def test_a_file_the_server_does_not_complete(self):
        """Unsloth's: without --dmtp5 and --vision in "args" the engine would start without drafter and pictures."""
        other = self.arg("--model", "/m/NemoChonk-Nano-95B-A7B-Preview-UD-Q4_K_XL-00001-of-00002.gguf")
        drafter = lambda c: c.update(nemochonk_dmtp5="/d.strata")  # noqa: E731
        self.assertEqual(self.bad(other), [])
        self.assertEqual(self.bad(drafter), [])
        self.assertEqual(len(self.bad(lambda c: (other(c), drafter(c)))), 1)
        self.assertEqual(self.bad(lambda c: (other(c), drafter(c), c["args"].extend(["--dmtp5", "/d.strata"]))), [])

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
            cfg = mk.make_config({"arch": "nemochonk", "args": ["--model", "/m/NemoChonk-GSQ-RCO.gguf"]}, [("/cuda", "0"), ("/hip", "0")], [9], 131072, 2048, "bf16", "hip", f.name)
            can = {k: {**v, "images": True} for k, v in INFO.items()}
            self.assertEqual(chk.problems(cfg, lambda e: can.get(e, {})), [])
            self.assertTrue(any("reads no pictures" in b for b in chk.problems(cfg, lambda e: INFO.get(e, {}))))
            self.assertTrue(any("must be" in b for b in chk.problems({**cfg, "nemochonk_vision_device": "tpu"}, lambda e: can.get(e, {}))))
            self.addCleanup(setattr, mk, "split_info", mk.split_info)
            mk.split_info = lambda exe: {"backend": exe.strip("/")}
            own = mk.make_config({"arch": "nemochonk", "args": ["--model", "/m/NemoChonk-GSQ-RCO.gguf"]}, [("/cuda", "0"), ("/hip", "0")], [9], 131072, 2048, "bf16", "hip", f.name, "/cuda:0", 30)
            self.assertEqual(own["args"][-6:], ["--vision-exe", "/cuda", "--vision-gpu", "0", "--vision-idle", "30"])
            self.assertEqual(own["nemochonk_vision_device"], "cpu")  # nothing of it on the host's card
            self.assertEqual(own["env"]["NCX_R4_EXPERTS"], "0")  # the helper shares the card of the NVIDIA stage
            self.assertNotIn("NCX_R4_EXPERTS", cfg["env"])
            beside_amd = mk.make_config({"arch": "nemochonk", "args": ["--model", "/m/NemoChonk-GSQ-RCO.gguf"]}, [("/cuda", "0"), ("/hip", "0")], [9], 131072, 2048, "bf16", "hip", f.name, "/hip:0")
            self.assertNotIn("NCX_R4_EXPERTS", beside_amd["env"])
            self.assertTrue(any("picture helper" in b for b in chk.problems(own, lambda e: can.get(e, {}))))
            can = {k: {**v, "picture_helper": True} for k, v in can.items()}
            self.assertEqual(chk.problems(own, lambda e: can.get(e, {})), [])
            on_cpu = mk.make_config({"arch": "nemochonk", "args": ["--model", "/m/NemoChonk-GSQ-RCO.gguf"]}, [("/cuda", "0"), ("/hip", "0")], [9], 131072, 2048, "bf16", "hip", f.name, "/hip:cpu")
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
                "args": ["--model", "/m/NemoChonk-GSQ-RCO.gguf", "--ctx", "8192", "--peer-auto", "--vision", "/v", "--kv", "q8_0", "--ram-gib", "20", "--spec", "1"]}
        kept = copy.deepcopy(base)
        cfg = mk.make_config(base, [("/cuda", "0"), ("/hip", "1")], [9], 131072, 2048, "bf16", "hip")
        self.assertEqual(base, kept)
        self.assertEqual(chk.problems(cfg, lambda e: INFO.get(e, {})), [])
        self.assertEqual(cfg["args"], ["--model", "/m/NemoChonk-GSQ-RCO.gguf", "--spec", "1", "--ctx", "131072", "--tmax", "2048", "--kv", "bf16", "--conversation-cache-mib", "0",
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


class Profile(unittest.TestCase):
    ROCPROF = """#!/bin/sh
[ "$1" = --help ] && { echo "--disable-signal-handlers"; exit 0; }
echo "$@" >> "$(dirname "$0")/calls"
while [ "$1" != -- ]; do shift; done; shift
ROCP_TOOL_LIBRARIES=/x/librocprofiler-sdk-tool.so ROCPROF_KERNEL_TRACE=1 exec "$@"
"""

    def test_the_profilers_start_the_right_programs(self):
        """AMD's settings reach the host and its AMD worker, never the 4070's process; nsys runs around that one alone, and a worker keeps descriptor 3."""
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            real = prun.script(t / "ncx", 'echo "ncx $* lib=$ROCP_TOOL_LIBRARIES home=$HOME"; [ "$1" = front-stage ] && echo hello >&3; exit 0\n')
            nsys = prun.script(t / "nsys", 'echo "nsys $*" > "$(dirname "$0")/nsys-calls"; while [ "${1#--}" != "$1" ]; do shift; done; [ "$1" = profile ] && shift; while :; do case "$1" in --*) shift;; -o) shift 2;; *) break;; esac; done; exec "$@"\n')
            (t / "rocprofv3").write_text(self.ROCPROF)
            (t / "rocprofv3").chmod(0o755)
            amd = prun.profiler_env(str(t / "rocprofv3"), t / "run")
            self.assertEqual(amd["ROCPROF_KERNEL_TRACE"], "1")
            self.assertIn("%pid%", (t / "calls").read_text())
            cfg = {"exe": "/h/strata-nemochonk", "env": {"HSA_ENABLE_SDMA": "0"}, "args": ["--front-exe", real, "--front-gpu", "0", "--front-exe", "/h/strata-nemochonk", "--draft-exe", real, "--vision-exe", "/h/strata-nemochonk:cpu"]}
            info = lambda exe: {"backend": "cuda" if exe == real else "hip"}  # noqa: E731
            for lib, tool in ((amd, ""), (None, nsys), (amd, nsys)):
                (t / "nsys-calls").unlink(missing_ok=True)
                got = prun.make(cfg, t / "run", lib, tool, info)
                self.assertEqual(cfg["args"][1], real, "the original is not changed")
                self.assertEqual((got["env"]["NCX_PROFILER_EXIT"], got["env"]["HSA_ENABLE_SDMA"]), ("1", "0"))
                self.assertEqual(got["env"].get("ROCPROF_KERNEL_TRACE"), "1" if lib else None)
                self.assertEqual([got["args"][5], got["args"][9]], [cfg["args"][5], cfg["args"][9]], "AMD programs stay")
                r, w = os.pipe()
                script = f'exec {got["args"][1]} "$@" 3>&{w}'
                p = subprocess.run(["bash", "-c", script, "bash", "front-stage", "--model", "a b"], env={**os.environ, **got["env"]}, pass_fds=(w,), capture_output=True, text=True)
                os.close(w)
                self.assertEqual(os.read(r, 100), b"hello\n", p.stderr)
                os.close(r)
                self.assertEqual(p.stdout, f"ncx front-stage --model a b lib= home={os.environ.get('HOME', '')}\n")
                self.assertEqual((t / "nsys-calls").exists(), bool(tool))
                (t / "nsys-calls").unlink(missing_ok=True)
                p = subprocess.run([got["args"][1], "split-info"], env={**os.environ, **got["env"]}, capture_output=True, text=True)
                self.assertIn("ncx split-info lib= ", p.stdout)
                self.assertFalse((t / "nsys-calls").exists(), "only the stage is profiled")

    def test_tables(self):
        """Three cards of 4, 3 and 5 ms per window, every part known; kernels of nsys with a clock that is 7 ms off."""
        rnd = random.Random(1)
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / "trace"
            d.mkdir()
            files = {r: [f"# role={r} monotonic_us=0 boottime_us=5000000 realtime_us=9000000000\n", "kind,pos,rows,a,b,c,t0,t1,t2,t3,t4,t5\n"] for r in ("host", "stage-0", "stage-1")}
            at, spans = 1e6, []
            for k in range(400):
                pos, rows, a = 100 + 3 * k, 4, 2
                phase = 1 if k < 200 else 2
                w0, w1 = at + 1000 + 100, at + 1000 + 100 + 4000 + 50
                files["stage-0"].append(f"window,{pos},{rows},0,-1,0,{w0},{w0 + 4000},0,0,0,0\n")
                files["stage-1"].append(f"window,{pos},{rows},0,-1,0,{w1},{w1 + 3000},0,0,0,0\n")
                t2 = w1 + 3000 + 150
                files["host"].append(f"cycle,{pos},{rows},{a},2,{16 * phase},{at},{at + 1000},{t2},{t2 + 5000},{t2 + 5020},{t2 + 5220}\n")
                spans += [(w0 + 200, w0 + 2000, "k_gdp"), (w0 + 2010, w0 + 3800, "k_expert")]
                at = t2 + 5220 + rnd.uniform(300, 900)
            for k in range(70):  # prefill: stage 1 needs longer the further it is
                files["stage-0"].append(f"chunk,{2000 * k},2000,0,0,0,{k * 1e4},{k * 1e4 + 6000},0,0,0,0\n")
                files["stage-1"].append(f"chunk,{2000 * k},2000,0,0,0,{k * 1e4},{k * 1e4 + 100 * k + 1000},0,0,0,0\n")
            files["host"].append(f"request,1300,1200,10,100,0,{0.9e6},{1e6},{at},0,0,0\n")
            for r, lines in files.items():
                (d / f"{r}-1.csv").write_text("".join(lines))
            text, x = prof.timeline(str(d))
            self.assertEqual({k: v["tokens"] for k, v in x["decode"].items()}, {"thinking": 600, "tool calls": 600, "all": 1200})
            for k, v in (("drafting before the window", 1.0), ("hand-off to stage 0", 0.1), ("stage 0 works", 4.0), ("hand-off to stage 1", 0.05), ("stage 1 works", 3.0), ("hand-off to the host", 0.15), ("host works, tokens known", 5.0), ("drafter catches up", 0.2)):
                self.assertAlmostEqual(x["way"][k], v, 3, k)
            self.assertAlmostEqual(x["decode"]["all"]["accepted"], 2 / 3, 5)
            self.assertAlmostEqual(x["works"]["stage-0"] / x["works"]["stage-1"], 4 / 3, 3)
            self.assertNotIn("ahead", x)
            p = x["prefill"]
            self.assertAlmostEqual(p["64K to 96K"]["pace"], 5.0, 3)
            self.assertAlmostEqual(p["64K to 96K"]["stage-0"], 3.0, 3)
            self.assertGreater(p["96K to 128K"]["stage-1"], 2 * p["16K to 32K"]["stage-1"])
            db = sqlite3.connect(Path(t) / "nvidia-stage-0.sqlite")
            db.executescript("create table TARGET_INFO_SESSION_START_TIME(utcEpochNs int); create table StringIds(id int, value text); create table CUPTI_ACTIVITY_KIND_KERNEL(start int, end int, shortName int);")
            db.execute("insert into TARGET_INFO_SESSION_START_TIME values(?)", (9000 * 10**9 + 7 * 10**6,))
            db.executemany("insert into StringIds values(?,?)", ((1, "k_gdp"), (2, "k_expert")))
            db.executemany("insert into CUPTI_ACTIVITY_KIND_KERNEL values(?,?,?)", ((int(a * 1e3), int(b * 1e3), 1 if n == "k_gdp" else 2) for a, b, n in spans))
            db.commit()
            db.close()
            text, x = prof.report(t, 5)
            k = x["stage-0"]["windows"]
            self.assertAlmostEqual(k["groups_ms"]["recurrent layers"], 1.8, 2)
            self.assertAlmostEqual(k["groups_ms"]["experts"], 1.79, 2)
            self.assertAlmostEqual(k["edges"], 0.1, 2)
            self.assertIn("# Kernels of stage-0", text)


class KeySearch(unittest.TestCase):
    @unittest.skipUnless(shutil.which("g++"), "needs g++")
    def test_kernels_on_the_processor(self):
        """The decode key search of both makes, lane by lane: right scores, the same bits for every size of the window, no access outside."""
        with tempfile.TemporaryDirectory() as t:
            for name, flags in (("nvidia", []), *((f"amd{n}", ["-DSTRATA_USE_HIP=1", "-D__GFX12__=1", f"-DWAY={n}"]) for n in (1, 2, 3))):
                exe = Path(t) / name
                subprocess.run(["g++", "-std=c++20", "-O1", "-w", "-pthread", *flags, str(Path(__file__).with_name("idx_window_test.cpp")), "-o", str(exe)], check=True)
                r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
                self.assertEqual(r.returncode, 0, name + r.stdout[-800:] + r.stderr[-300:])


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


class CheckTokS(unittest.TestCase):
    def test_the_receivers_clock(self):
        import check_tok_s
        row = {"completion_tokens": 200, "predicted_n": 200, "predicted_ms": 2000, "wall_s": 4.0, "error": None,
               "phases": {"reasoning": {"chunks": 60, "seconds": 1.0}, "content": {"chunks": 0, "seconds": 0.0}, "tool_calls": {"chunks": 40, "seconds": 0.6}}}
        r = check_tok_s.rates([row, {**row, "error": "x"}, {**row, "predicted_ms": None}])
        self.assertEqual([round(r[k], 3) for k in ("strata", "received", "pieces", "per_piece", "with_wait")], [100, 125, 62.5, 2, 50])
        self.assertIsNone(check_tok_s.rates([{**row, "phases": {}}]))

if __name__ == "__main__":
    unittest.main()
