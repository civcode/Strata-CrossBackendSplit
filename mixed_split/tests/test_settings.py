#!/usr/bin/env python3
"""settings.hpp lists exactly the STRATA_MIXED_* environment variables the engine reads, and setup, the guide and the example configs use no others.  No GPU.

    python3 mixed_split/tests/test_settings.py
"""
import contextlib
import io
import re
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
NAME = re.compile(r"\bSTRATA_MIXED_[A-Z0-9_]+\b")
BUILD = {"STRATA_MIXED_SPLIT", "STRATA_MIXED_SPLIT_TESTS"}       # build options, no environment variables
LIST = ROOT / "mixed_split/include/strata/mixed_split/settings.hpp"


def files(*places):
    for p in places:
        p = ROOT / p
        yield from ([p] if p.is_file() else (x for x in p.rglob("*") if x.suffix in (".cpp", ".hpp", ".cu", ".cuh", ".json", ".md", ".py")))


def known():
    return set(re.findall(r'^ {4}"(STRATA_MIXED_[A-Z0-9_]+)",$', LIST.read_text(encoding="utf-8"), re.M))


class Settings(unittest.TestCase):
    def test_the_list_is_what_the_engine_reads(self):
        read = set()
        for f in files("src", "include", "mixed_split/include", "mixed_split/src"):
            if f != LIST:
                read |= set(re.findall(r'"(STRATA_MIXED_[A-Z0-9_]+)"', f.read_text(encoding="utf-8", errors="replace")))
        self.assertEqual(read, known())

    def test_everything_else_uses_these_names(self):
        for f in files("src", "include", "mixed_split/include", "mixed_split/configs", "setup.py", "serve", "docs/MIXED_SPLIT.md", "docs/ARCHITECTURE.md", "README.md"):
            wrong = set(NAME.findall(f.read_text(encoding="utf-8", errors="replace"))) - known() - BUILD
            self.assertFalse(wrong - {"STRATA_MIXED_"}, f"{f.relative_to(ROOT)}: {sorted(wrong)}")

    def test_the_server_shows_the_engine_s_warning(self):
        from serve import server
        done = threading.Event()
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "engine.log"
            log.write_text("strata serve: unknown setting STRATA_MIXED_C3: ignored (see docs/MIXED_SPLIT.md)\n" * 2, encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                threading.Timer(0.8, done.set).start()
                server.narrate_start(str(log), 0, [], done)
        self.assertEqual(out.getvalue().count("[strata] unknown setting STRATA_MIXED_C3: ignored (see docs/MIXED_SPLIT.md)"), 1)


if __name__ == "__main__":
    unittest.main()
