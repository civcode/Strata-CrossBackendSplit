#!/usr/bin/env python3
"""A stand-in for the drafter's file (.strata v3.1), for the fake GPU runtime:  make_toy_dmtp.py OUT.strata

Real tensor names, shapes and formats, and no weights: the file is sparse.  It takes the real load path and the real draft
steps through the program; what they draft means nothing."""
import json
import struct
import sys

H, EXPERTS, LAT, IDIM = 3072, 512, 768, 4096
SLAB = 4096  # an expert's bytes (the loader copies them, nothing reads them here)
P = "mtp_layers.0."
Q = {"mtp_linear.weight": (H, 2 * H), P + "attention.wq.weight": (4096, H), P + "attention.wo.weight": (H, 4096),
     P + "shared_experts.w1.weight": (IDIM, H), P + "shared_experts.w2.weight": (H, IDIM)}
BF = {"mtp_norm_e.weight": (H,), "mtp_norm_h.weight": (H,), "mtp_norm.weight": (H,), P + "attention_norm.weight": (H,),
      P + "attention.wk.weight": (256, H), P + "attention.wv.weight": (256, H), P + "ffn_norm.weight": (H,), P + "shortcut_moe_pre_norm.weight": (H,),
      P + "gate.weight": (EXPERTS, H), P + "routed_expert_down_proj.weight": (LAT, H), P + "routed_expert_up_proj.weight": (H, LAT)}


def zstd(data):
    """One frame of raw blocks."""
    out = struct.pack("<IBI", 0xFD2FB528, 0xA0, len(data))
    for at in range(0, len(data), 1 << 17):
        part = data[at:at + (1 << 17)]
        out += struct.pack("<I", (at + len(part) == len(data)) | len(part) << 3)[:3] + part
    return out


def main():
    ts, off = [], 0
    def add(name, fmt, shape, size):
        nonlocal off
        ts.append({"name": name, "format": fmt, "shape": list(shape), "offset": off, "bytes": size, "fwht128": False})
        off += (size + 255) // 256 * 256
    for name, (n, k) in Q.items():
        add(name, "S8_K", (n, k), n * k + n * k // 64 * 4)
    for name, shape in BF.items():
        n = 1
        for s in shape:
            n *= s
        add(name, "BF16", shape, n * 2)
    add(P + "router_biases", "F32", (EXPERTS,), EXPERTS * 4)
    manifest = zstd(json.dumps({"num_experts": EXPERTS, "trunk_tensors": ts}).encode())
    sizes = [len(manifest), off, EXPERTS * 4, EXPERTS * 32, EXPERTS * SLAB, 0]
    at, table = 4096, []
    for n in sizes:
        table.append((at, n))
        at += (n + 4095) // 4096 * 4096
    with open(sys.argv[1], "wb") as f:
        f.truncate(at)
        f.write(b"STRATA\0\1" + struct.pack("<IHHQ", 3, 0, 6, 0))
        for i, (o, n) in enumerate(table):
            f.seek(0x20 + 64 * i)
            f.write(struct.pack("<QQ", o, n))
        f.seek(table[0][0])
        f.write(manifest)
        f.seek(table[2][0])
        f.write(struct.pack(f"<{EXPERTS}f", *[1 / (i + 1) for i in range(EXPERTS)]))
        f.seek(table[3][0])
        for i in range(EXPERTS):  # codecs, the slab, where w2 begins
            f.write(struct.pack("<BBBBHHQIIIf", 0, 0, 7, 7, 0, 0, i * SLAB, SLAB, SLAB // 2, 0, 0.0))
    print(f"{sys.argv[1]}: {len(ts)} tensors, {EXPERTS} experts")


if __name__ == "__main__":
    main()
