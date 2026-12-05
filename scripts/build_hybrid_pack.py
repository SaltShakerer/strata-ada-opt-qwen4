"""Build a zero-copy hybrid expert pack:

    gate/up  <- UD-IQ1_M shard 1   (IQ1_M on layers 0-7, IQ2_XXS on 8-39; both GU-supported)
    down     <- trunk40.gguf       (IQ3_XXS / IQ3_S; the supported high-quality down)
    dense    <- copy of pack-IQ2_S (unchanged)

Writes native_experts.txt v4 with a per-role shard column
(`IQ1M,IQ1M,` -> gate/up from the IQ1_M shard, down from the --native trunk).
No expert bytes are rewritten: every role is read in place.

Result: avg blob ~945,357 B (9.02 GiB of experts) vs the current 1,119,027 B (10.67 GiB),
with no kernel change (gu types 29/16 and down types 18/21 are all in STRATA_GU_FMTS /
STRATA_D_FMTS).
"""
from __future__ import annotations
import os
import shutil
import struct
import sys
from pathlib import Path

BENCH = Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench"))
OUT = BENCH / "swarm" / "zeta" / "pack-hybrid"
BASE_PACK = BENCH / "packs" / "pack-IQ2_S"
TRUNK = BENCH / "work" / "trunk40.gguf"
IQ1M = BENCH / "models" / "Qwen4-35B-A3B-UD-IQ1_M-00001-of-00002.gguf"

N_EMBD, N_FF, N_EXPERT, N_LAYERS = 2048, 512, 256, 40
TYPE_NAME = {16: "IQ2_XXS", 17: "IQ2_XS", 18: "IQ3_XXS", 21: "IQ3_S", 22: "IQ2_S", 29: "IQ1_M"}
# bytes per 256 weights (super-block) for the types we use
BLOCK = {16: (256, 66), 17: (256, 74), 18: (256, 98), 21: (256, 110), 22: (256, 82), 29: (256, 56)}
SCALAR = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?",
          10: "<Q", 11: "<q", 12: "<d"}


def read_gguf(path: Path):
    f = open(path, "rb")
    assert f.read(4) == b"GGUF", path
    struct.unpack("<I", f.read(4))[0]
    n_tensors = struct.unpack("<Q", f.read(8))[0]
    n_kv = struct.unpack("<Q", f.read(8))[0]

    def rstr():
        n = struct.unpack("<Q", f.read(8))[0]
        return f.read(n).decode("utf-8", "replace")

    def rval(t):
        if t == 8:
            return rstr()
        if t == 9:
            at = struct.unpack("<I", f.read(4))[0]
            n = struct.unpack("<Q", f.read(8))[0]
            if at == 8:
                return [rstr() for _ in range(n)]
            fmt = SCALAR[at]
            return list(struct.unpack("<" + fmt[1] * n, f.read(struct.calcsize(fmt) * n)))
        fmt = SCALAR[t]
        return struct.unpack(fmt, f.read(struct.calcsize(fmt)))[0]

    kv = {}
    for _ in range(n_kv):
        k = rstr()
        t = struct.unpack("<I", f.read(4))[0]
        kv[k] = rval(t)
    tensors = {}
    for _ in range(n_tensors):
        name = rstr()
        nd = struct.unpack("<I", f.read(4))[0]
        dims = [struct.unpack("<Q", f.read(8))[0] for _ in range(nd)]
        tt = struct.unpack("<I", f.read(4))[0]
        off = struct.unpack("<Q", f.read(8))[0]
        tensors[name] = {"dims": dims, "type": tt, "offset": off}
    end = f.tell()
    f.close()
    align = int(kv.get("general.alignment", 32))
    data_start = (end + align - 1) // align * align
    return kv, tensors, data_start


def row_bytes(t: int, n: int) -> int:
    b, s = BLOCK[t]
    return (n // b) * s


def main() -> int:
    _, T_trunk, ds_trunk = read_gguf(TRUNK)
    _, T_iq1m, ds_iq1m = read_gguf(IQ1M)
    OUT.mkdir(parents=True, exist_ok=True)

    # --- dense/index/tokenizer from the known-good pack (hardlinked: same volume) ---
    for name in ("index.txt", "dense.bin", "conversions.json", "compat-bf16.json"):
        src, dst = BASE_PACK / name, OUT / name
        if src.exists() and not dst.exists():
            try:
                os.link(src, dst)
            except OSError:
                shutil.copyfile(src, dst)
    tok_src, tok_dst = BASE_PACK / "tokenizer", OUT / "tokenizer"
    if tok_src.exists() and not tok_dst.exists():
        shutil.copytree(tok_src, tok_dst)

    # --- the source files the engine reads beside the --native shard ---
    for src in (TRUNK, IQ1M):
        dst = OUT / src.name
        if not dst.exists():
            try:
                os.link(src, dst)
            except OSError:
                print("hardlink failed for", src, "- creating a copy is NOT done; abort")
                return 1

    iq1m_name = IQ1M.name
    lines = []
    total = 0
    print("lyr gu_type d_type  gate_off      up_off        down_off      blob")
    for b in range(N_LAYERS):
        g = T_iq1m[f"blk.{b}.ffn_gate_exps.weight"]
        u = T_iq1m[f"blk.{b}.ffn_up_exps.weight"]
        d = T_trunk[f"blk.{b}.ffn_down_exps.weight"]
        if g["type"] != u["type"]:
            print(f"layer {b}: gate/up type mismatch in the IQ1_M file"); return 1
        gt, dt = g["type"], d["type"]
        if gt not in BLOCK or dt not in BLOCK:
            print(f"layer {b}: unsupported type {gt}/{dt}"); return 1
        if g["dims"] != [N_EMBD, N_FF, N_EXPERT] or d["dims"] != [N_FF, N_EMBD, N_EXPERT]:
            print(f"layer {b}: unexpected dims {g['dims']} / {d['dims']}"); return 1
        gate_off = ds_iq1m + g["offset"]
        up_off = ds_iq1m + u["offset"]
        down_off = ds_trunk + d["offset"]
        gu_pair = N_FF * row_bytes(gt, N_EMBD)              # one gate (or up) tensor per expert
        dn_blob = N_EMBD * row_bytes(dt, N_FF)
        blob = 2 * gu_pair + dn_blob
        lines.append("%d %d %d %d %d %d %d %d %s,%s," %
                     (b, gt, dt, total, blob, gate_off, up_off, down_off, iq1m_name, iq1m_name))
        total += blob * N_EXPERT
        if b < 3 or b == 8 or b == 39:
            print(f"{b:3d} {TYPE_NAME[gt]:8s} {TYPE_NAME[dt]:7s} {gate_off:13d} {up_off:13d} "
                  f"{down_off:13d} {blob:8d}")

    head = ("# strata native experts v4: layer gu_type d_type offset blob_bytes gate_off up_off down_off "
            "[shard | gate,up,down] (n_expert %d, total %d; absolute offsets in %s, or in the named shard "
            "beside it - per role where the column is gate,up,down)\n" % (N_EXPERT, total, TRUNK.name))
    (OUT / "native_experts.txt").write_text(head + "".join(l + "\n" for l in lines), encoding="utf-8", newline="\n")
    print(f"\nnative_experts.txt v4 written to {OUT}")
    print(f"hybrid experts: {total:,} B = {total/2**30:.3f} GiB  avg blob {total/(N_LAYERS*N_EXPERT):,.0f} B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
