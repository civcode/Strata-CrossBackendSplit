"""The start script `mistral5-nano`, with stand-ins for the engines and the server:  python3 mixed_split/tests/test_nano.py"""
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ENGINE = '#!/bin/sh\necho \'{{"protocol": 10, "build": "x", "backend": "{}"{}}}\'\n'
SERVER = """import json, os, signal, sys, time
cfg = json.load(open(sys.argv[sys.argv.index("--config") + 1]))
print("sdma", os.environ.get("HSA_ENABLE_SDMA"), cfg["env"]["HSA_ENABLE_SDMA"], "ctx", cfg["ctx"], "any", "--any-model" in sys.argv, flush=True)
def end(*_):
    print("signal", flush=True); time.sleep(1); print("engine ended", flush=True); sys.exit(0)
signal.signal(signal.SIGINT, end); signal.signal(signal.SIGTERM, end)
print("ready:", flush=True)
time.sleep(60)
"""


class Nano(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "mixed_split").mkdir()
        shutil.copy(REPO / "mistral5-nano", self.root / "mistral5-nano")
        shutil.copytree(REPO / "mixed_split" / "tools", self.root / "mixed_split" / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        for path, backend in (("build-ncx-cuda-daily/ncx", "cuda"), ("build-ncx-hip-daily/strata-nemochonk", "hip")):
            self.write(path, ENGINE.format(backend, ', "images": true, "picture_helper": true, "picture_helper_cpu": true')).chmod(0o755)
        self.write("terminal/serve/server.py", SERVER)
        (self.root / "terminal/.venv/bin").mkdir(parents=True)
        (self.root / "terminal/.venv/bin/python").symlink_to(sys.executable)
        old = ["--model", str(self.write("m.gguf", "")), "--ctx", "131072"]
        self.write("out/handoff-m0001/nano-hip.json", json.dumps({"arch": "nemochonk", "exe": "/x", "args": old, "args_written": old, "nemochonk_dmtp5": str(self.root / "x/d"), "log": "/old.log"}))
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = str(s.getsockname()[1])

    def write(self, path, text):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def test_former_name(self):
        link = REPO / "nano"  # ./nano, the name until 2027-01-02, in older handoffs and in the Human User's hands
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), (REPO / "mistral5-nano").resolve())
        r = subprocess.run([str(link)], capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, "./mistral5-nano triple-256k" in r.stdout), (0, True), r.stderr)

    def nano(self, *args):
        return subprocess.run([sys.executable, str(self.root / "mistral5-nano"), *args], capture_output=True, text=True, timeout=30)

    def start(self, name):
        p = subprocess.Popen([sys.executable, str(self.root / "mistral5-nano"), name, "--port", self.port], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(lambda: p.poll() is None and os.killpg(p.pid, signal.SIGTERM))
        seen = ""
        while "ready:" not in seen:
            ln = p.stdout.readline()
            self.assertTrue(ln, seen)
            seen += ln
        return p, seen

    def test_every_layout_gives_a_right_config(self):
        for name in ("triple-256k", "triple-128k", "dual-128k"):
            r = self.nano(name, "--dry-run")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            cfg = json.loads((self.root / f"out/nano/{name}.json").read_text())
            self.assertEqual(cfg["ctx"], 262144 if "256k" in name else 131072)
            self.assertNotIn("args_written", cfg)
            self.assertEqual(cfg["args"].count("--front-exe"), 1 if name.startswith("dual") else 2)
            self.assertTrue(cfg["log"].endswith(f"out/nano/{name}.log"))

    def test_conversation_cache2_way_back(self):
        for path, backend in (("build-ncx-cuda-chats2/ncx", "cuda"), ("build-ncx-hip-chats2/strata-nemochonk", "hip")):
            self.write(path, ENGINE.format(backend, "")).chmod(0o755)
        r = self.nano("triple-256k", "--dry-run", "--build", "chats2")
        self.assertEqual(r.returncode, 0, r.stderr)
        cfg = json.loads((self.root / "out/nano/triple-256k.json").read_text())
        self.assertIn("build-ncx-hip-chats2", cfg["exe"])
        self.assertTrue(any("build-ncx-cuda-chats2" in arg for arg in cfg["args"]))

    def test_pictures_need_the_module_and_the_build(self):
        def config(*args):
            r = self.nano("triple-256k", "--dry-run", *args)
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads((self.root / "out/nano/triple-256k.json").read_text()), r.stdout
        for path, backend in (("build-ncx-cuda-split/ncx", "cuda"), ("build-ncx-hip-split/strata-nemochonk", "hip")):
            self.write(path, ENGINE.format(backend, "")).chmod(0o755)
        self.assertIn("text only", config()[1])
        module = str(self.write("x/NemoChonk-Nano-95B-A7B-Vision.strata", ""))
        self.assertNotIn("nemochonk_vision", config("--build", "split")[0])  # the older build
        cfg, words = config()
        self.assertEqual((cfg["nemochonk_vision"], cfg["nemochonk_vision_device"]), (module, "cpu"))
        self.assertIn("text and pictures (cpu, loaded when needed)", words)
        self.assertIn("build-ncx-hip-daily", cfg["exe"])
        at = cfg["args"].index("--vision-exe")
        self.assertEqual(cfg["args"][at + 1:at + 6], [cfg["exe"], "--vision-gpu", "cpu", "--vision-idle", "60"])
        self.assertIn("(cpu, loaded at the start)", config("--vision-unload-after", "-1")[1])
        for place, build, card, layers in (("4070", "cuda", "0", ["12", "16"]), ("r9700-1", "hip", "0", ["14", "14"]), ("r9700-2", "hip", "1", ["14", "14"])):
            args = config("--vision", place, "--vision-unload-after", "5")[0]["args"]
            at = args.index("--vision-exe")
            self.assertIn(f"build-ncx-{build}-daily", args[at + 1])
            self.assertEqual(args[at + 2:at + 6], ["--vision-gpu", card, "--vision-idle", "5"])
            self.assertEqual([args[i + 1] for i, a in enumerate(args) if a == "--front-layers"], layers)
        self.write("build-ncx-hip-daily/strata-nemochonk", ENGINE.format("hip", ', "images": true, "picture_helper": true'))  # the build of report m0009
        cfg, words = config()
        self.assertNotIn("--vision-exe", cfg["args"])
        self.assertIn("(cpu, loaded at the start)", words)
        self.assertIn("--vision-exe", config("--vision", "r9700-1")[0]["args"])
        self.write("build-ncx-hip-daily/strata-nemochonk", ENGINE.format("hip", ', "images": true'))
        self.assertIn("no build with a picture helper", self.nano("dual-128k", "--dry-run", "--vision", "r9700-1").stderr)

    def test_overlap_prefill(self):
        for option, env, word in (([], "1", "all cards at once"), (["--overlap-prefill", "on"], "1", "all cards at once"), (["--overlap-prefill", "off"], "0", "card after card")):
            r = self.nano("triple-256k", "--dry-run", *option)
            self.assertIn(word, r.stdout)
            self.assertEqual(json.loads((self.root / "out/nano/triple-256k.json").read_text())["env"].get("NCX_SPLIT_AHEAD"), env)
        for path, backend in (("build-ncx-cuda-pictures/ncx", "cuda"), ("build-ncx-hip-pictures/strata-nemochonk", "hip")):
            self.write(path, ENGINE.format(backend, "").replace("10", "9")).chmod(0o755)
        self.assertIn("card after card", self.nano("triple-256k", "--dry-run", "--build", "pictures").stdout)

    def test_conversation_cache(self):
        def cache(*args):
            r = self.nano("triple-256k", "--dry-run", *args)
            self.assertEqual(r.returncode, 0, r.stderr)
            got = json.loads((self.root / "out/nano/triple-256k.json").read_text())["args"]
            return got[got.index("--conversation-cache-mib") + 1], r.stdout
        self.assertEqual(cache()[0], "0")  # the stand-in is a build without it
        self.assertIn("leave out --conversation-cache-gib", self.nano("triple-256k", "--dry-run", "--conversation-cache-gib", "4").stderr)
        for path, backend in (("build-ncx-cuda-daily/ncx", "cuda"), ("build-ncx-hip-daily/strata-nemochonk", "hip")):
            self.write(path, ENGINE.format(backend, ', "chat_cache": true')).chmod(0o755)
        self.assertEqual(cache()[0], "8192")
        self.assertIn("up to 8 GiB of RAM for other conversations", cache()[1])
        self.assertEqual((cache("--conversation-cache-gib", "2.5")[0], cache("--conversation-cache-gib", "0")[0]), ("2560", "0"))

    def test_overlap_mtp(self):
        def env(*args):
            r = self.nano("triple-256k", "--dry-run", *args)
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads((self.root / "out/nano/triple-256k.json").read_text())["env"].get("NCX_SPLIT_WRITE_AHEAD"), r.stdout
        self.assertIn("leave out --overlap-mtp", self.nano("triple-256k", "--dry-run", "--overlap-mtp", "on").stderr)
        for path, backend in (("build-ncx-cuda-daily/ncx", "cuda"), ("build-ncx-hip-daily/strata-nemochonk", "hip")):
            self.write(path, ENGINE.format(backend, ', "write_ahead": true')).chmod(0o755)
        self.assertEqual(env()[0], "0")
        self.assertNotIn("windows overlapped", env()[1])
        self.assertEqual(env("--overlap-mtp", "on")[0], "1")
        self.assertIn("MTP windows overlapped", env("--overlap-mtp", "on")[1])

    def test_drafter(self):
        def config(*args, ok=True):
            r = self.nano(*args, "--dry-run")
            self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
            return json.loads((self.root / f"out/nano/{args[0]}.json").read_text()) if ok else r.stderr, r.stdout
        self.assertIn("process of its own", config("triple-256k", "--drafter", "4070", ok=False)[0])
        for path, backend in (("build-ncx-cuda-daily/ncx", "cuda"), ("build-ncx-hip-daily/strata-nemochonk", "hip")):
            self.write(path, ENGINE.format(backend, ', "far_drafter": true')).chmod(0o755)
        for name, place, exe, card, r4 in (("triple-256k", "4070", "build-ncx-cuda-daily/ncx", "0", "0"), ("triple-256k", "r9700-1", "build-ncx-hip-daily/strata-nemochonk", "0", None),
                                           ("dual-128k", "4070", "build-ncx-cuda-daily/ncx", "0", None)):
            cfg, words = config(name, "--drafter", place)
            at = cfg["args"].index("--draft-exe")
            self.assertEqual(cfg["args"][at:at + 4], ["--draft-exe", str(self.root / exe), "--draft-gpu", card])
            self.assertEqual(cfg["env"].get("NCX_R4_EXPERTS"), r4)
            self.assertIn(f"drafter on {place}", words)
        for args in ((), ("--drafter", "r9700-2")):  # the last card: as before
            cfg, words = config("triple-256k", *args)
            self.assertNotIn("--draft-exe", cfg["args"])
            self.assertNotIn("drafter on", words)

    def test_fast(self):
        def config(*args):
            r = self.nano("triple-256k", "--dry-run", *args)
            self.assertEqual(r.returncode, 0, r.stderr)
            cfg = json.loads((self.root / "out/nano/triple-256k.json").read_text())
            at = cfg["args"].index("--draft-exe") if "--draft-exe" in cfg["args"] else None
            return cfg["env"].get("NCX_SPLIT_WRITE_AHEAD"), None if at is None else ("cuda" if "cuda" in cfg["args"][at + 1] else "hip") + cfg["args"][at + 3]
        self.assertIn("--fast", self.nano("triple-256k", "--dry-run", "--fast", "--build", "daily").stderr)  # the stand-in is a build without it
        for path, backend in (("build-ncx-cuda-daily/ncx", "cuda"), ("build-ncx-hip-daily/strata-nemochonk", "hip")):
            self.write(path, ENGINE.format(backend, ', "write_ahead": true, "far_drafter": true, "images": true, "picture_helper": true')).chmod(0o755)
        self.assertEqual(config(), ("0", None))
        self.assertEqual(config("--fast"), ("1", "cuda0"))
        self.assertEqual(config("--fast"), config("--overlap-mtp", "on", "--drafter", "4070"))
        def layers(*args):
            config(*args)
            a = json.loads((self.root / "out/nano/triple-256k.json").read_text())["args"]
            return [a[i + 1] for i, x in enumerate(a) if x == "--front-layers"]
        self.assertEqual([layers("--fast"), layers(), layers("--fast", "--layers", "14,14,12"), layers("--fast", "--drafter", "r9700-2")], [["13", "14"], ["14", "14"], ["14", "14"], ["14", "14"]])
        def guesses():
            e = json.loads((self.root / "out/nano/triple-256k.json").read_text())["env"]
            return e.get("NCX_OVERLAP_DRAFTS"), e.get("NCX_WRITE_AHEAD_MIN")
        self.assertEqual(guesses(), (None, None))  # a build that cannot limit them
        exe = self.root / "build-ncx-hip-daily/strata-nemochonk"
        exe.write_text(exe.read_text() + "# NCX_OVERLAP_DRAFTS\n")
        config("--fast")
        self.assertEqual(guesses(), ("1", "0.15"))
        config()
        self.assertEqual(guesses(), (None, None))
        self.assertEqual(config("--fast", "--drafter", "r9700-1"), ("1", "hip0"))  # what is given wins, also when it is the default
        self.assertEqual(config("--drafter", "r9700-2", "--fast"), ("1", None))
        self.assertEqual(config("--fast", "--overlap-mtp", "off"), ("0", "cuda0"))
        self.assertIn("no room", self.nano("triple-256k", "--dry-run", "--fast", "--vision", "4070").stderr)
        self.assertEqual(config("--fast", "--vision", "4070", "--layers", "9,16,15"), ("1", "cuda0"))
        self.assertEqual(self.nano("dual-128k", "--dry-run", "--fast", "--vision", "4070").returncode, 0)

    def test_former_names(self):
        for path, backend in (("build-ncx-cuda-daily/ncx", "cuda"), ("build-ncx-hip-daily/strata-nemochonk", "hip")):
            self.write(path, ENGINE.format(backend, ', "write_ahead": true, "chat_cache": true, "images": true, "picture_helper": true')).chmod(0o755)
        self.write("x/NemoChonk-Nano-95B-A7B-Vision.strata", "")
        made = []
        for args in (("two-128k", "--read-ahead", "off", "--write-ahead=on", "--vision", "r9700-1", "--vision-idle", "-1", "--chats", "3"),
                     ("dual-128k", "--overlap-prefill", "off", "--overlap-mtp=on", "--vision", "r9700-1", "--vision-unload-after", "-1", "--conversation-cache-gib", "3")):
            r = self.nano(*args, "--dry-run")
            self.assertEqual(r.returncode, 0, r.stderr)
            made.append((r.stdout, (self.root / "out/nano/dual-128k.json").read_text()))
            self.assertEqual(r.stderr.count(" now"), 5 if args[0] == "two-128k" else 0)
        self.assertEqual(*made)
        r = self.nano("dual-128k", "--dry-run", "--overlap-read", "off")
        self.assertIn("--overlap-read is called --overlap-prefill now", r.stderr)
        self.assertIn("prefill card after card", r.stdout)
        for part in ('"3072"', '"-1"', '"NCX_SPLIT_AHEAD": "0"', '"NCX_SPLIT_WRITE_AHEAD": "1"'):
            self.assertIn(part, made[0][1])

    def test_settings_of_the_shell(self):
        """An older and a newer build get every setting under the name they read; what the shell says is shown, wins, and is in the config."""
        def config(shell, *args):
            r = subprocess.run([sys.executable, str(self.root / "mistral5-nano"), "triple-256k", "--dry-run", *args], capture_output=True, text=True, timeout=30, env={**os.environ, **shell})
            self.assertEqual(r.returncode, 0, r.stderr)
            return {k: v for k, v in json.loads((self.root / "out/nano/triple-256k.json").read_text())["env"].items() if k.startswith("NCX_") and k != "NCX_W2_COLSKIP"}, r.stdout
        more = ', "write_ahead": true, "far_drafter": true'
        for build, words in (("win", "# NCX_OVERLAP_DRAFTS\n"), ("names", "# NCX_OVERLAP_PREFILL NCX_OVERLAP_MTP_DRAFTS\n")):
            for path, backend in ((f"build-ncx-cuda-{build}/ncx", "cuda"), (f"build-ncx-hip-{build}/strata-nemochonk", "hip")):
                self.write(path, ENGINE.format(backend, more) + words).chmod(0o755)
        old, new = ("--fast", "--build", "win"), ("--fast", "--build", "names")
        r4 = {"NCX_R4_EXPERTS": "0"}  # the drafter is on the 4070
        self.assertEqual(config({}, *old), ({**r4, "NCX_SPLIT_AHEAD": "1", "NCX_SPLIT_WRITE_AHEAD": "1", "NCX_OVERLAP_DRAFTS": "1", "NCX_WRITE_AHEAD_MIN": "0.15"}, config({}, *old)[1]))
        plain = {**r4, "NCX_OVERLAP_PREFILL": "1", "NCX_OVERLAP_MTP": "1"}
        self.assertEqual(config({}, *new)[0], plain)  # the engine knows the best values itself
        self.assertNotIn("shell", config({}, *new)[1])
        exe = self.root / "build-ncx-hip-win/strata-nemochonk"
        before = exe.read_text()
        exe.write_text(before + "# NCX_KEEP_AWAKE_MS\n")  # as the build of report m0036
        self.assertEqual([config(shell, *args)[0].get("NCX_KEEP_AWAKE_MS") for shell, args in (({}, old), ({"NCX_KEEP_GPU_AWAKE_EVERY_MS": "0"}, old), ({}, ("--build", "win")))], ["1", "0", None])
        exe.write_text(before)
        exe = self.root / "build-ncx-hip-names/strata-nemochonk"
        before = exe.read_text()
        exe.write_text(before + "# NCX_KEEP_GPU_AWAKE_EVERY_MS\n")  # as `daily`
        self.assertEqual([config(shell, "--build", "names", *args)[0].get("NCX_KEEP_GPU_AWAKE_EVERY_MS") for shell, args in (({}, ()), ({"NCX_KEEP_AWAKE_MS": "0"}, ()), ({}, ("--fast",)))], ["1", "0", None])
        exe.write_text(before)
        for name in "NCX_WRITE_AHEAD_MIN", "NCX_OVERLAP_MTP_MIN_CHANCE":
            self.assertEqual(config({name: "0.4"}, *old)[0]["NCX_WRITE_AHEAD_MIN"], "0.4")
            got, words = config({name: "0.4"}, *new)
            self.assertEqual(got, {**plain, "NCX_OVERLAP_MTP_MIN_CHANCE": "0.4"})
            self.assertIn("from your shell: NCX_OVERLAP_MTP_MIN_CHANCE=0.4", words)
            self.assertEqual("NCX_WRITE_AHEAD_MIN is called NCX_OVERLAP_MTP_MIN_CHANCE now" in words, name == "NCX_WRITE_AHEAD_MIN")
            got, words = config({name: ""}, *new)
            self.assertEqual(got, plain)
            self.assertIn(f"{name} is empty in your shell and counts as not set", words)
            self.assertEqual(config({name: ""}, *old)[0]["NCX_WRITE_AHEAD_MIN"], "0.15")
        self.assertEqual(config({"NCX_WRITE_AHEAD_MIN": "0.4", "NCX_OVERLAP_MTP_MIN_CHANCE": "0.2"}, *new)[0]["NCX_OVERLAP_MTP_MIN_CHANCE"], "0.2")
        for shell, was, now in (({"NCX_IDX_MMA": "0"}, "0", "old"), ({"NCX_KEY_SEARCH": "old"}, "0", "old"), ({"NCX_IDX_MMA": "2"}, None, "new"), ({"NCX_KEY_SEARCH": "new"}, None, "new")):
            self.assertEqual((config(shell, *old)[0].get("NCX_IDX_MMA"), config(shell, *new)[0].get("NCX_KEY_SEARCH")), (was, now))
        got, words = config({"NCX_SPLIT_WRITE_AHEAD": "1", "NCX_W2_COLSKIP": "1", "NCX_IDX_MMA_AMD": "1", "NCX_R4_EXPERTS": "1"}, *new, "--overlap-mtp", "off")
        self.assertEqual(got, {**plain, "NCX_OVERLAP_MTP": "0"})
        for part in ("--overlap-mtp decides", "--zero-skip decides", "NCX_IDX_MMA_AMD is gone", "NCX_R4_EXPERTS from your shell is not used"):
            self.assertIn(part, words)

    def test_unsloths_files(self):
        """--model: the first of the two files, the layers from the engines' plan, and the options Strata's server would leave out for such a file."""
        plans = {"cuda": (17.0, 16.2), "hip": (32.0, 31.0)}
        for path, backend in (("build-ncx-cuda-daily/ncx", "cuda"), ("build-ncx-hip-daily/strata-nemochonk", "hip")):
            card, free = plans[backend]
            code = f"""#!{sys.executable}
import json, sys
if sys.argv[1] == "plan-stages":
    open({str(self.root / 'asked')!r}, "a").write(" ".join(sys.argv[2:]) + "\\n")
    print(json.dumps({{"layers": 40, "card_gib": {card}, "budget_gib": {free}, "ranges": [[b, e, e - b, 0, {free} - 2 - 1.25 * (e - b) - 2 * ("--dmtp5" in sys.argv)] for b in range(40) for e in range(b + 1, 41)]}}))
else:
    print(json.dumps({{"protocol": 12, "build": "x", "backend": "{backend}", "images": True, "picture_helper": True, "picture_helper_cpu": True, "write_ahead": True, "far_drafter": True}}))
"""
            self.write(path, code).chmod(0o755)
        ista = self.write("models/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-GGUF/IQ3_XXS/NemoChonk-Nano-95B-A7B-Preview-GSQ-RCO-IQ3_XXS.gguf", "")
        base = self.root / "out/handoff-m0001/nano-hip.json"
        cfg = json.loads(base.read_text())
        drafter, pictures = self.write("x/d", ""), self.write("x/NemoChonk-Nano-95B-A7B-Vision.strata", "")
        base.write_text(json.dumps({**cfg, "args": ["--model", str(ista), "--ctx", "131072"], "model_name": "nemochonk-gsq-rco-iq3_xxs", "nemochonk_dmtp5": str(drafter)}))

        def run(*args):
            r = self.nano("triple-256k", "--dry-run", *args)
            return r, json.loads((self.root / "out/nano/triple-256k.json").read_text()) if r.returncode == 0 else {}
        r, cfg = run()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([x for x in cfg["args"] if x in ("--dmtp5", "--vision")], [])  # the server adds them for this file
        self.assertFalse((self.root / "asked").exists())

        r, _ = run("--model", "ud-q4_k_xl")
        self.assertIn("no first file", r.stderr)
        folder = "models/NemoChonk-Nano-95B-A7B-Preview-GGUF/UD-Q4_K_XL/NemoChonk-Nano-95B-A7B-Preview-UD-Q4_K_XL-0000{}-of-00002.gguf"
        first = self.write(folder.format(1), "")
        r, _ = run("--model", "ud-q4_k_xl")
        self.assertIn("missing: 00002", r.stderr)
        self.write(folder.format(2), "")
        sys.path.insert(0, str(REPO / "terminal"))
        from serve import nemochonk_kind
        for more, layers in ((), ["10", "16"]), (("--fast",), ["9", "15"]), (("--layers", "6,17,17"), ["6", "17"]), (("--vision", "4070"), ["7", "19"]):
            r, cfg = run("--model", "UD-Q4_K_XL", *more)
            self.assertEqual(r.returncode, 0, r.stderr)
            args = cfg["args"]
            got = [args[i + 1] for i, x in enumerate(args) if x == "--front-layers"]
            self.assertEqual(got, layers, more)
            self.assertEqual((args[args.index("--model") + 1], cfg["model_name"]), (str(first), "nemochonk-ud-q4_k_xl"))
            self.assertIn("UD-Q4_K_XL", r.stdout)
            self.assertEqual("measured layers" in r.stdout, more in ((), ("--fast",)))
            self.assertEqual("planned layers" in r.stdout, "--vision" in more)  # no room for the measured ones
            started = nemochonk_kind.engine_args(cfg, announce=False)  # what Strata's server really starts
            for flag, file in ("--dmtp5", drafter), ("--vision", pictures):
                self.assertEqual([started[i + 1] for i, x in enumerate(started) if x == flag], [str(file)], (flag, more))
            self.assertEqual(started[:len(args)], args)
        self.assertIn(str(first), (self.root / "asked").read_text())

    def test_every_setting_has_one_name(self):
        """What the engine reads is what ncx_settings.py says, and no name is one of Strata's own."""
        sys.path.insert(0, str(REPO / "mixed_split" / "tools"))
        from ncx_settings import FORMER, NEW
        code = "".join(p.read_text(encoding="utf-8") for p in sorted((REPO / "engine/src/nemochonk/ncx").iterdir()) if p.is_file())
        self.assertEqual(sorted(set(re.findall(r'(?:setting(?:_on)?\(|ByPhase \w+\{)"(NCX_\w+)"', code))), sorted([*FORMER.values(), *NEW]))
        self.assertEqual(sorted(set(re.findall(r'getenv\("(NCX_\w+)"', code)) & {*FORMER, *FORMER.values()}), [])

    def test_long_prompts(self):
        """Builds with Strata 0.2.47 get the settings of report m0030, older ones do not; the shell's own values win."""
        def env():
            self.assertEqual(self.nano("triple-256k", "--dry-run").returncode, 0)
            e = json.loads((self.root / "out/nano/triple-256k.json").read_text())["env"]
            return [e.get(k) for k in ("NCX_DSA_FILTER", "NCX_IDX_TILE", "NCX_R4_EXPERTS")]
        self.assertEqual(env(), [None, None, None])
        exe = self.root / "build-ncx-hip-daily/strata-nemochonk"
        exe.write_text(exe.read_text() + "# NCX_IDX_WIN\n")
        self.assertEqual(env(), ["0", "64", "0"])
        os.environ["NCX_IDX_TILE"] = "16"
        self.addCleanup(os.environ.pop, "NCX_IDX_TILE")
        self.assertEqual(env(), ["0", "16", "0"])

    def test_no_second_copy_unless_asked_for(self):
        for path, backend in (("build-ncx-cuda-daily/ncx", "cuda"), ("build-ncx-hip-daily/strata-nemochonk", "hip")):
            self.write(path, ENGINE.format(backend, ', "far_drafter": true, "images": true, "picture_helper": true')).chmod(0o755)
        for args in (("triple-256k",), ("triple-256k", "--vision", "r9700-1"), ("triple-256k", "--zero-skip", "off"), ("dual-128k",), ("dual-128k", "--drafter", "4070")):
            r = self.nano(*args, "--dry-run")
            self.assertEqual(r.returncode, 0)
            self.assertNotIn("zero-skip", r.stdout)
            self.assertEqual(json.loads((self.root / f"out/nano/{args[0]}.json").read_text())["env"]["NCX_W2_COLSKIP"], "0", args)
        self.assertIn("cannot skip zeros", self.nano("triple-256k", "--dry-run", "--zero-skip", "on").stderr)  # a build from before 0.2.45
        self.write("build-ncx-hip-daily/strata-nemochonk", ENGINE.format("hip", ', "images": true, "picture_helper": true') + "# NCX_W2_COLSKIP\n").chmod(0o755)
        self.assertIn("zero-skip on", self.nano("dual-128k", "--dry-run", "--vision", "r9700-2", "--zero-skip", "on").stdout)
        self.assertEqual(json.loads((self.root / "out/nano/dual-128k.json").read_text())["env"]["NCX_W2_COLSKIP"], "1")

    def test_the_list_says_what_a_layout_contains(self):
        self.assertIn("256K context; layers: 14 on the 4070, 14 on the first R9700, 12 on the second R9700", self.nano().stdout)
        self.assertIn("--layers 12,16,12 --zero-skip off", self.nano("triple-256k-blender").stderr)

    def test_own_layers(self):
        def front(*args):
            r = self.nano(*args, "--dry-run")
            self.assertEqual(r.returncode, 0, r.stderr)
            got = json.loads((self.root / f"out/nano/{args[0]}.json").read_text())["args"]
            return [got[i + 1] for i, x in enumerate(got) if x == "--front-layers"]
        self.assertEqual(front("triple-256k"), ["14", "14"])
        self.assertEqual(front("triple-256k", "--layers", "14,13,13"), ["14", "13"])
        self.assertEqual(front("triple-256k", "--layers", "12,14,14", "--vision", "4070"), ["12", "14"])
        self.assertEqual(front("dual-128k", "--layers", "20,20"), ["20"])
        for bad in ("14,13", "14,13,12", "40,0,0", "x"):
            self.assertIn("3 numbers that add up to 40, for example 14,14,12", self.nano("triple-256k", "--dry-run", "--layers", bad).stderr)

    def test_words_instead_of_a_traceback(self):
        self.assertIn("triple-256k", self.nano().stdout)
        self.assertIn("no 'x'", self.nano("x").stderr)
        (self.root / "m.gguf").unlink()
        self.assertIn("model file is not there", self.nano("dual-128k", "--dry-run").stderr)
        (self.root / "build-ncx-cuda-daily/ncx").unlink()
        self.assertIn("not built yet: build-ncx-cuda-daily/ncx", self.nano("triple-256k").stderr)

    def test_start_stop_and_logs(self):
        for sig, whole in ((signal.SIGINT, True), (signal.SIGTERM, False), (signal.SIGHUP, False)):
            p, seen = self.start("triple-256k")
            self.assertIn("sdma 0 0 ctx 262144 any True", seen)
            second = self.nano("dual-128k", "--port", self.port)
            self.assertIn("already running", second.stderr)
            os.killpg(p.pid, sig) if whole else p.send_signal(sig)  # Ctrl+C reaches the whole group
            self.assertIn("engine ended", p.stdout.read())
            self.assertEqual(p.wait(20), 0)
        log = self.root / "out/nano/triple-256k-console.log"
        self.assertIn("engine ended", log.read_text())
        self.assertTrue(log.with_name(log.name + ".previous").exists())

    def test_a_second_ctrl_c_does_not_reach_the_server(self):
        """The server ends the engine with SIGKILL on a second one."""
        for first in (signal.SIGINT, signal.SIGTERM):
            p, _ = self.start("triple-256k")
            for sig in (first, signal.SIGINT, signal.SIGINT, signal.SIGHUP):
                os.killpg(p.pid, sig)
                time.sleep(0.15)
            said = p.stdout.read()
            self.assertEqual((said.count("signal\n"), said.count("engine ended"), p.wait(20)), (1, 1, 0), said)
            self.assertIn("already stopping", said)

    def test_a_used_port(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", int(self.port)))
            s.listen()
            self.assertIn("is in use", self.nano("dual-128k", "--port", self.port).stderr)


if __name__ == "__main__":
    unittest.main()
