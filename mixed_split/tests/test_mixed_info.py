#!/usr/bin/env python3
"""mixed_split/tools/mixed_info.py: the facts of a cross-backend split install, without a GPU or a server.

    python3 mixed_split/tests/test_mixed_info.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "mixed_split" / "tools"))
import mixed_info as mi  # noqa: E402

CFG = {"exe": "/x/engine/strata", "backend": "hip", "gpu": [0], "parallel": 1, "env": {"HSA_ENABLE_SDMA": "0"},
       "args": ["--native", "/m/a.gguf", "--spec", "5", "--mmap-experts", "--pipeline-windows", "2",
                "--front-exe", "/x/engine-front/strata", "--front-layers", "15",
                "--front-arg", "--vram-reserve-mib", "--front-arg", "450", "--vram-reserve-mib", "700"]}
LOG = """[strata] 2026-12-10 21:55:47 engine started: /x/engine/strata --serve --pipeline-windows 2
strata serve: mixed split: front stage started (PID 1, /x/engine-front/strata): layers 0-14 there, 15-... here
strata generate: layer split: CUDA0 runs layers 15-16
strata serve: --pipeline-windows: a request with repetition penalties (penalty_last_n) decodes serially
strata serve: decode expert cache hit rate: 97.0% (97 hits / 100 lookups)
[strata] 2026-12-10 22:19:21 engine started: /x/engine/strata --serve --pipeline-windows 0
strata serve: mixed split: front stage started (PID 2, /x/engine-front/strata): layers 0-14 there, 15-... here
strata generate: expert cache 13946 slots, 24.21 GiB of VRAM; policy is
strata serve: --pipeline-windows: a request with repetition penalties (penalty_last_n) decodes serially
strata serve: decode expert cache hit rate: 99.5% (995 hits / 1000 lookups)
strata serve: decode expert cache hit rate: 99.8% (998 hits / 1000 lookups)
strata serve: non-finite logits (#879) in a prompt window at position 5
"""


class Config(unittest.TestCase):
    def test_front_args_are_not_host_options(self):
        c = mi.config_facts(CFG)
        self.assertTrue(c["mixedgpu"])
        self.assertEqual(c["front_args"], ["--vram-reserve-mib", "450"])
        self.assertEqual(c["options"]["--vram-reserve-mib"], "700")          # the host's own value
        self.assertEqual(c["options"]["--front-layers"], "15")
        self.assertIs(c["options"]["--mmap-experts"], True)

    def test_vanilla_config(self):
        self.assertFalse(mi.config_facts({"args": ["--native", "/m.gguf"]})["mixedgpu"])


class Logs(unittest.TestCase):
    def test_newest_start_only(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.log"
            p.write_text(LOG)
            f = mi.log_facts(p)
        self.assertEqual(f["server_starts"], 2)
        self.assertEqual(f["serial_decode_notices"], {"repetition penalties (penalty_last_n)": 1})
        self.assertTrue(any("non-finite" in ln for ln in f["key_lines"]))
        self.assertTrue(any("13946 slots" in ln for ln in f["key_lines"]))
        self.assertFalse(any("layer split" in ln for ln in f["key_lines"]))     # the earlier start's layout is left out
        self.assertFalse(any("hit rate" in ln for ln in f["key_lines"]))        # summarised instead
        self.assertEqual(f["hit_rates"], [99.5, 99.8])

    def test_missing_log(self):
        self.assertIsNone(mi.log_facts(Path("/no/such.log")))
        self.assertIsNone(mi.log_facts(None))


class Builds(unittest.TestCase):
    def test_setup_stamp_and_cmake_cache(self):
        with tempfile.TemporaryDirectory() as d:
            eng, bld = Path(d) / "engine", Path(d) / "build-hip"
            eng.mkdir(); bld.mkdir()
            (eng / "strata").write_bytes(b"")
            (eng / "BUILD.json").write_text(json.dumps({"backend": "hip", "archs": ["gfx1201"], "mixed_split": True, "src": "x"}))
            (bld / "CMakeCache.txt").write_text("STRATA_MMQ:BOOL=ON\nSTRATA_PREFILL_MMQ:BOOL=ON\nCMAKE_HIP_ARCHITECTURES:STRING=gfx1201\n"
                                                "SOMETHING_ELSE:BOOL=ON\n")
            b = mi.build_facts(str(eng / "strata"), bld)
        self.assertTrue(b["exists"])
        self.assertEqual(b["setup_stamp"], {"backend": "hip", "archs": ["gfx1201"], "mixed_split": True})
        self.assertEqual(b["cmake"], {"STRATA_MMQ": "ON", "STRATA_PREFILL_MMQ": "ON", "CMAKE_HIP_ARCHITECTURES": "gfx1201"})

    def test_no_engine(self):
        self.assertIsNone(mi.build_facts(None, Path("/x")))


class Report(unittest.TestCase):
    def collect(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(mi.sb, "gpu_info_local", return_value={"gpus": [{"name": "NVIDIA GeForce RTX 4070 Ti SUPER",
                                                                                  "vram_mib": 16376, "driver": "580", "pcie": "gen4 x4"}]}), \
                mock.patch.object(mi.sb, "amd_cards_local", return_value=[{"name": "AMD Radeon AI PRO R9700", "vram_mib": 32624}]), \
                mock.patch.object(mi, "launch_check", return_value="passed"):
            log = Path(d) / "s.log"
            log.write_text(LOG)
            return mi.collect(cfg=CFG, log=log, kernel=False)

    def test_render_names_both_makes_and_the_log(self):
        text = mi.render(self.collect())
        self.assertIn("NVIDIA: NVIDIA GeForce RTX 4070 Ti SUPER", text)
        self.assertIn("AMD: AMD Radeon AI PRO R9700", text)
        self.assertIn("launch check: passed", text)
        self.assertIn("2 server starts in the log", text)
        self.assertIn("lowest 99.5%", text)

    def test_redaction_removes_the_home_folder(self):
        red = mi.sb.redactor()
        text = red(f"engine at {Path.home()}/models/x.gguf")
        self.assertNotIn(str(Path.home()), text)

    def test_bench_section(self):
        with mock.patch.object(mi, "collect", return_value=self.collect()):
            lines = mi.bench_section(CFG)
        self.assertEqual(lines[0], "## Cross-backend split")
        self.assertTrue(any("front stage: --vram-reserve-mib 450" in ln for ln in lines))
        self.assertTrue(any("serial-decode notices" in ln for ln in lines))


LOG_1PLUS2 = """strata serve: mixed split: front stage started (PID 70765, <strata>/engine-front/strata): layers 0-14 there, 15-... here
strata generate: expert cache 7680 slots, 10.71 GiB of VRAM; policy is
strata generate: layer split: CUDA1 holds its weights, session [31, 48) and the head; 28.14 GiB free
strata generate: expert cache 8192 slots, 13.09 GiB of VRAM; policy is
strata generate: layer split: CUDA1 runs layers 31-47, expert cache 8704 slots (16.17 GiB), 8704 of its 8704 profiled pairs; slot 0 verified
strata generate: layer split: CUDA0 runs layers 15-30
strata serve: mixed split: shared hand-off memory 640.8 MiB (8 window rows, 8192 prompt rows), attached
strata serve: --pipeline-windows 2: two verifiers per stage, 2 stages overlap across windows (decode too; the GDN snapshots beside the window)
strata serve: --pipeline-windows: a request with repetition penalties (penalty_last_n) decodes serially""".splitlines()

LOG_1PLUS1 = """strata serve: mixed split: front stage started (PID 2, <strata>/engine-front/strata): layers 0-14 there, 15-... here
strata generate: expert cache 7680 slots, 10.71 GiB of VRAM; policy is
strata generate: expert cache 13946 slots, 24.21 GiB of VRAM; policy is
strata serve: mixed split: shared hand-off memory 2560.8 MiB (8 window rows, 32768 prompt rows), attached""".splitlines()

INFO = {"gpus": {"nvidia": [{"name": "NVIDIA GeForce RTX 4070 Ti SUPER"}],
                 "amd": [{"name": "AMD Radeon AI PRO R9700"}, {"name": "AMD Radeon AI PRO R9700"}, {"name": "AMD Radeon Graphics"}]}}


class LayoutSummary(unittest.TestCase):
    def test_one_nvidia_two_amd(self):
        info = {**INFO, "config": {"options": {"--pipeline-windows": "2"}}}
        out = "\n".join(mi.layout_summary(LOG_1PLUS2, {"gpu": [0, 1], "args": []}, info))
        self.assertIn("layers 0-14   RTX 4070 Ti SUPER (CUDA front stage)", out)
        self.assertIn("expert cache 7,680 slots (10.7 GiB)", out)
        self.assertIn("layers 15-30  Radeon AI PRO R9700 #1 (HIP)", out)
        self.assertIn("expert cache 8,192 slots (13.1 GiB)", out)
        self.assertIn("layers 31-47  Radeon AI PRO R9700 #2 (HIP) + output head", out)
        self.assertIn("expert cache 8,704 slots (16.2 GiB)", out)
        self.assertIn("640.8 MiB shared memory (8 window rows, 8,192 prompt rows)", out)
        self.assertIn("pipelined windows (--pipeline-windows 2); requests with repetition penalties decode serially (1 notice)", out)
        self.assertNotIn("CUDA0", out)
        self.assertNotIn("CUDA1", out)

    def test_one_nvidia_one_amd(self):
        info = {**INFO, "config": {"options": {"--pipeline-windows": "0"}}}
        out = "\n".join(mi.layout_summary(LOG_1PLUS1, {"gpu": 0, "args": []}, info))
        self.assertIn("layers 15-end  Radeon AI PRO R9700 (HIP) + output head", out)
        self.assertIn("expert cache 13,946 slots (24.2 GiB)", out)
        self.assertIn("serial windows (--pipeline-windows 0)", out)

    def test_nothing_to_summarise(self):
        self.assertEqual(mi.layout_summary(["strata serve: something else"], {}, INFO), [])


class Hardware(unittest.TestCase):
    """--hardware: the short report for the hardware table"""
    NV = {"gpus": [{"name": "NVIDIA GeForce RTX 4070 Ti SUPER", "vram_mib": 16376, "driver": "580.1", "pcie": "gen4 x4"}], "cuda": "13.0"}
    AMD = [{"name": "AMD Radeon AI PRO R9700", "vram_mib": 32624, "driver": "amdgpu in kernel 7.0.0", "pcie": "gen5 x8"}] * 2 + [
        {"name": "AMD Radeon Graphics", "vram_mib": 512, "driver": "amdgpu in kernel 7.0.0"}]
    CFG = {**CFG, "model_name": "qwen3.8-flash-next-iq3_xxs", "layer_split": "32"}

    def report(self, amd=None, smi=("gfx1201", "gfx1201", "gfx1036"), cfg=None, kfd=()):
        def cmd(c, timeout=15):
            if c[:2] == ["amd-smi", "static"]:
                return json.dumps({"gpu_data": [{"gpu": i, "asic": {"market_name": "x", "asic_serial": "0xSERIAL", "target_graphics_version": a}} for i, a in enumerate(smi)]})
            return "8.9\n" if "--query-gpu=compute_cap" in c else "Cuda compilation tools, release 13.0, V13.0.88\n" if c[-1] == "--version" else ""
        with mock.patch.object(mi.sb, "run_cmd", cmd), mock.patch.object(mi.sb, "gpu_info_local", return_value=json.loads(json.dumps(self.NV))), \
                mock.patch.object(mi.sb, "amd_cards_local", return_value=self.AMD if amd is None else amd), mock.patch.object(mi, "amd_without_smi", return_value=[]), \
                mock.patch.object(mi, "kfd_archs", return_value=list(kfd)), mock.patch.object(mi, "rocm_facts", return_value={"ROCm version": "10.1.0"}), \
                mock.patch.object(mi, "cuda_toolkits", return_value=["/usr/local/cuda-13.0 (13.0)", "/usr/local/cuda (13.0)"]):
            return mi.render_hardware(mi.hardware(self.CFG if cfg is None else cfg))

    @staticmethod
    def row(text):
        return next(ln for ln in text.splitlines() if ln.endswith("| STATUS |"))

    def test_row_for_the_table(self):
        with mock.patch.object(mi, "read", side_effect=lambda p: 'PRETTY_NAME="Ubuntu 24.04.5 LTS"\n' if str(p) == "/etc/os-release" else ""):
            self.assertEqual(self.row(self.report()), "| Qwen3.8-Flash-Next | RTX 4070 Ti SUPER | 2\u00d7 R9700 | Ubuntu 24.04 | 13.0 | 10.1 | STATUS |")
        self.assertIn("| RTX 4070 Ti SUPER | RX 7900 XTX |", self.row(self.report(amd=[{"name": "AMD Radeon RX 7900 XTX", "vram_mib": 24560}], smi=("gfx1100",))))

    def test_pcie_names_the_slot_first(self):
        self.assertEqual(mi.pcie_text("gen1 x4 (the slot can do gen4 x4)"), "gen4 x4 (gen1 x4 at the moment)")
        self.assertEqual(mi.pcie_text("gen4 x16 (at most; gen1 x4 now)"), "gen4 x16 (gen1 x4 at the moment)")
        self.assertEqual(mi.pcie_text("gen5 x8"), "gen5 x8")

    def test_nvidia_link_comes_from_the_slot(self):
        """A card that could do x16 in a slot with 4 lanes: nvidia-smi names x16 as its maximum."""
        with tempfile.TemporaryDirectory() as d:
            port = Path(d) / "pci0000:00" / "0000:00:01.1"
            card = port / "0000:04:00.0"
            card.mkdir(parents=True)
            for node, top, width in ((port, "32.0", "4"), (card, "16.0", "16")):
                for n, v in (("current_link_speed", "2.5 GT/s PCIe"), ("current_link_width", "4"), ("max_link_speed", top + " GT/s PCIe"), ("max_link_width", width)):
                    (node / n).write_text(v)
            devices = Path(d) / "devices"
            devices.mkdir()
            (devices / "0000:04:00.0").symlink_to(card)
            with mock.patch.object(mi.sb, "run_cmd", lambda c, timeout=15: "00000000:04:00.0\n" if "pci.bus_id" in c[1] else "8.9\n"):
                got = mi.nvidia_hardware([{"name": "NVIDIA GeForce RTX 4070 Ti SUPER", "pcie": "gen4 x16 (at most; gen1 x4 now)"}], devices)
        self.assertEqual((got[0]["arch"], mi.pcie_text(got[0]["pcie"])), ("sm_89", "gen4 x4 (gen1 x4 at the moment)"))
        self.assertNotIn("04:00", json.dumps(got))

    def test_built_in_graphics_are_not_a_card_of_the_split(self):
        text = self.report()
        self.assertIn("| Built-in graphics (not used by the split) | Radeon Graphics (gfx1036) |", text)
        self.assertNotIn("Graphics", self.row(text))

    def test_no_serial_numbers_and_no_paths(self):
        text = self.report()
        self.assertNotIn("SERIAL", text)
        self.assertNotIn("/x/engine", text)
        self.assertNotIn("/usr/local", text)

    def test_architecture_unknown_rather_than_wrong(self):
        two = self.AMD[:1] + [{**self.AMD[0], "name": "AMD Radeon RX 7900 XTX", "vram_mib": 24560}]
        text = self.report(amd=two, smi=(), kfd=("gfx1100", "gfx1201"))              # the kernel's order may be another one
        self.assertIn("Radeon AI PRO R9700, 32 GB + Radeon RX 7900 XTX, 24 GB", text)
        self.assertIn("2x Radeon AI PRO R9700, 32 GB (gfx1201)", self.report(amd=self.AMD[:2], smi=(), kfd=("gfx1201", "gfx1201")))

    def test_before_an_install(self):
        text = self.report(cfg={})
        self.assertTrue(self.row(text).startswith("| ? | RTX 4070 Ti SUPER |"))       # no model chosen yet
        self.assertNotIn("Run config", text)

    def test_model_title(self):
        self.assertEqual([mi.model_title(x) for x in ("qwen3.8-flash-next-q2_0", "another-model", None)], ["Qwen3.8-Flash-Next", "another-model", "?"])

    def test_gfx_name(self):
        self.assertEqual([mi.gfx_name(x) for x in (120001, 110000, 100306, 90012)], ["gfx1201", "gfx1100", "gfx1036", "gfx90c"])


if __name__ == "__main__":
    unittest.main()
