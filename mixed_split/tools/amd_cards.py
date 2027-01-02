"""The AMD cards of this PC, for mixed_info.py. On `main` both functions are in tools/strata_bench.py; here that file is upstream's, unchanged."""
from __future__ import annotations

import json
import os
import platform
from pathlib import Path

from strata_bench import run_cmd

PCIE_GEN = {2.5: 1, 5.0: 2, 8.0: 3, 16.0: 4, 32.0: 5, 64.0: 6}


def amd_slot_link(dev: Path) -> str | None:
    """The PCIe link a card really has: the slowest and narrowest link on its way to the CPU.  Radeon cards sit behind a
    switch on the card itself, so the GPU's own link reads x16 at full speed even in an x8 slot (MIXED_SPLIT)."""
    def val(node: Path, name: str) -> float:
        return float((node / name).read_text(encoding="utf-8").split()[0])

    def label(sp: float, wd: int) -> str:
        gen = PCIE_GEN.get(sp)
        return f"{'gen' + str(gen) if gen else str(sp) + ' GT/s'} x{wd}"

    now, best = [], []
    for node in [dev, *dev.parents]:
        try:
            cur = (val(node, "current_link_speed"), int(val(node, "current_link_width")))
            top = (val(node, "max_link_speed"), int(val(node, "max_link_width")))
        except (OSError, ValueError, IndexError):
            if now:
                break                                  # past the root port
            continue
        if cur[0] > 0 and cur[1] > 0:
            now.append(cur)
            best.append(top)
    if not now:
        return None
    cur = (min(x[0] for x in now), min(x[1] for x in now))
    # what the link could do: each link's own maximum is the lower of its two ends (a card's port lists x16 in an x8 slot)
    links = list(zip(best, best[1:])) or [(best[0], best[0])]
    top = (min(min(a[0], b[0]) for a, b in links), min(min(a[1], b[1]) for a, b in links))
    if cur == top or cur[0] > top[0] or cur[1] > top[1]:
        return label(*cur)
    return f"{label(*cur)} (the slot can do {label(*top)})"


def amd_cards_local() -> list[dict]:
    """The AMD cards as amd-smi numbers them (name, VRAM, driver), also on a PC that has an NVIDIA card too."""
    def amd_json(args):
        try:
            return json.loads(run_cmd(["amd-smi", "static"] + args + ["--json"]).strip() or "{}").get("gpu_data") or []
        except ValueError:
            return []
    try:
        bdf = {e.get("gpu"): (e.get("bdf") or "") for e in json.loads(run_cmd(["amd-smi", "list", "--json"]).strip() or "[]")}
    except ValueError:
        bdf = {}
    drv = {e.get("gpu"): ((e.get("driver") or {}).get("version") or "") for e in amd_json(["--driver"])}
    cards = []
    for e in amd_json(["--asic"]):
        name = ((e.get("asic") or {}).get("market_name") or "").strip()
        vram, link = None, None
        for dev in Path("/sys/class/drm").glob("card[0-9]*/device"):
            try:
                if bdf.get(e.get("gpu")) and os.path.basename(os.path.realpath(dev)).lower() == bdf[e["gpu"]].lower():
                    vram = int((dev / "mem_info_vram_total").read_text(encoding="utf-8").strip()) >> 20
                    link = amd_slot_link(Path(os.path.realpath(dev)))
            except (OSError, ValueError):
                pass
        d = drv.get(e.get("gpu"), "")
        if d.upper() in ("", "N/A"):                   # the in-kernel amdgpu has no version of its own
            d = (Path("/sys/module/amdgpu/version").read_text(encoding="utf-8").strip()
                 if Path("/sys/module/amdgpu/version").is_file() else "amdgpu in kernel " + platform.release())
        cards.append({"name": name or "AMD GPU", "vram_mib": vram, "driver": d,
                      **({"pcie": link} if link else {})})
    return cards
