#!/usr/bin/env python3
"""A tiny stand-in for a NemoChonk GGUF, for the fake GPU runtime:  make_toy_gguf.py OUT.gguf

Real tensor names and shapes (ncx fixes them at compile time), 8 blocks instead of 40, and no weights: the file is sparse,
every tensor, expert and token row starts with 16 bytes of its own, which the fake kernels use as its identity."""
import hashlib
import os
import struct
import sys

F32, BF16, IQ3_S, IQ1_S = 0, 30, 21, 19
BYTES = {F32: (1, 4), BF16: (1, 2), IQ3_S: (256, 110), IQ1_S: (256, 50)}
H = 3072
#          block: mixer, feed-forward
BLOCKS = [("gdp", "dense"), ("gdp", "moe"), ("dsa", "moe"), ("gdp", "dense"), ("gdp", "moe"), ("dsa", "dense"), ("gdp", "moe"), ("gdp", "dense")]


def tensors():
    yield "token_embd.weight", IQ3_S, (H, 262144)
    yield "output.weight", IQ3_S, (H, 262144)
    yield "output_norm.weight", BF16, (H,)
    yield "hc_head_read.weight", F32, (3,)
    for b, (mixer, ffn) in enumerate(BLOCKS):
        p = f"blk.{b}."
        for part in ("attn", "ffn"):
            yield f"{p}{part}_norm.weight", BF16, (H,)
            yield f"{p}hc_{part}_read.weight", F32, (3,)
            yield f"{p}hc_{part}_write.weight", F32, (3,)
            yield f"{p}hc_{part}_mix.weight", F32, (3, 3)
        if mixer == "gdp":
            yield p + "ssm_a.weight", F32, (24,)
            yield p + "ssm_dt.bias", F32, (24,)
            yield p + "ssm_norm.weight", BF16, (1536,)
            yield p + "ssm_conv1d.weight", F32, (4, 16896)
            for n, rows in (("attn_q", 3072), ("attn_k", 9216), ("attn_v", 4608), ("attn_gate", 1536), ("ssm_alpha", 24), ("ssm_beta", 72)):
                yield f"{p}{n}.weight", IQ3_S, (H, rows)
            yield p + "attn_output.weight", IQ3_S, (1536, H)
        else:
            yield p + "attn_q.weight", IQ3_S, (H, 4096)
            yield p + "attn_k.weight", BF16, (H, 256)
            yield p + "attn_v.weight", BF16, (H, 256)
            yield p + "attn_output.weight", IQ3_S, (4096, H)
            yield p + "indexer.q_norm.weight", BF16, (H,)
            yield p + "indexer.q_norm.bias", BF16, (H,)
            yield p + "indexer.attn_q_b.weight", BF16, (H, 512)
            yield p + "indexer.attn_k.weight", BF16, (H, 128)
            yield p + "indexer.k_norm.weight", BF16, (128,)
            yield p + "indexer.k_norm.bias", BF16, (128,)
            yield p + "indexer.proj.weight", BF16, (H, 4)
        if ffn == "dense":
            yield p + "ffn_up.weight", IQ3_S, (H, 12288)
            yield p + "ffn_down.weight", IQ3_S, (12288, H)
        else:
            yield p + "ffn_up_exps.weight", IQ1_S, (768, 4096, 512)
            yield p + "ffn_down_exps.weight", IQ1_S, (4096, 768, 512)
            yield p + "hc_moe_read.weight", F32, (3,)
            yield p + "ffn_pre_exp_norm.weight", BF16, (H,)
            yield p + "ffn_gate_inp.weight", BF16, (H, 512)
            yield p + "exp_probs_b.bias", F32, (512,)
            yield p + "ffn_latent_down.weight", BF16, (H, 768)
            yield p + "ffn_latent_up.weight", BF16, (768, H)
            yield p + "ffn_up_shexp.weight", IQ3_S, (H, 4096)
            yield p + "ffn_down_shexp.weight", IQ3_S, (4096, H)


def size(kind, dims):
    n = 1
    for d in dims:
        n *= d
    block, b = BYTES[kind]
    return n // block * b


def text(s):
    return struct.pack("<Q", len(s)) + s.encode()


def main():
    ts, off = [], 0
    for name, kind, dims in tensors():
        ts.append((name, kind, dims, off))
        off += (size(kind, dims) + 63) // 64 * 64
    kv = text("general.architecture") + struct.pack("<I", 8) + text("nemochonk")
    kv += text("nemochonk.block_count") + struct.pack("<II", 4, len(BLOCKS))
    kv += text("nemochonk.expert_count") + struct.pack("<II", 4, 512)
    kv += text("general.alignment") + struct.pack("<II", 4, 64)
    head = b"GGUF" + struct.pack("<IQQ", 3, len(ts), 4) + kv
    for name, kind, dims, o in ts:
        head += text(name) + struct.pack("<I", len(dims)) + b"".join(struct.pack("<Q", d) for d in dims) + struct.pack("<IQ", kind, o)
    start = (len(head) + 63) // 64 * 64
    with open(sys.argv[1], "wb") as f:
        f.write(head)
        f.truncate(start + off)
        for name, kind, dims, o in ts:
            # one mark per tensor, per expert, per token
            parts = dims[2] if len(dims) == 3 else dims[1] if name == "token_embd.weight" else 1
            for e in range(parts):
                f.seek(start + o + e * (size(kind, dims) // parts))
                f.write(hashlib.md5(f"{name}/{e}".encode()).digest()[:min(16, size(kind, dims))])
    print(f"{sys.argv[1]}: {len(ts)} tensors, {off / 2**30:.2f} GiB, {os.stat(sys.argv[1]).st_blocks * 512 / 2**20:.1f} MiB on disk")


if __name__ == "__main__":
    main()
