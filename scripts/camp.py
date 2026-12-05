"""Build/bench configuration for the Qwen4 Ada campaign.

One place that names: engine binaries (stock vs campaign), the model artifacts, and the
canonical launch profile. Every experiment goes through here so arms stay comparable.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

HERE = Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench"))

# stock, shipped engine (release 0.2.26 / engine 0.1.74) -- never modified
STOCK_ENGINE = HERE / "engine" / "strata.exe"
# campaign builds
CAMPAIGN_BUILD = HERE / "src" / "strata" / "engine" / "build" / "q4_campaign"
CAMPAIGN_ENGINE = CAMPAIGN_BUILD / "strata.exe"

PACK = HERE / "packs" / "pack-IQ2_S"
TRUNK = HERE / "work" / "trunk40.gguf"
PROFILE = HERE / "work" / "expert-profile-40x256.bin"
PLE = HERE / "models" / "Qwen4-35B-A3B-UD-IQ2_S-00002-of-00002.gguf"
MTP_RT = HERE / "work" / "mtp-rt"
TOKENIZER = PACK / "tokenizer"


def engine_args(ctx=8192, kv="fp16", reserve="0", spec="2", prefill="4096",
                batch=None, mtp=False, batch_mtp=False, extra=None):
    a = [
        "--pack", str(PACK),
        "--native", str(TRUNK),
        "--native-dense-gguf", str(TRUNK),
        "--ple-gguf", str(PLE),
        "--expert-profile", str(PROFILE),
        "--expert-cache", "auto",
        "--prefill", str(prefill),
        "--max-context", str(ctx),
        "--kv", kv,
        "--vram-reserve-mib", reserve,
        "--spec", spec,
    ]
    if batch and int(batch) > 1:
        a += ["--batch", str(batch)]
    if mtp:
        a += ["--mtp", str(MTP_RT), "--spec", "4", "--spec-min-p", "0.5"]
        if batch_mtp:
            a.append("--batch-mtp")
    if extra:
        a += extra
    return a


def write_config(name, engine, port=9400, ctx=8192, kv="fp16", batch=None,
                 mtp=False, batch_mtp=False, extra=None, env=None, reserve="0"):
    """A run config the Control server can start (it invokes [exe, --serve, *args])."""
    args = engine_args(ctx=ctx, kv=kv, reserve=reserve, batch=batch, mtp=mtp,
                       batch_mtp=batch_mtp, extra=extra)
    cfg = {
        "exe": str(engine),
        "args": args,
        "cwd": str(engine.parent),
        "tokenizer": str(TOKENIZER),
        "model_name": f"qwen4-iq2s-{name}",
        "arch": "qwen4exp_q4_lite",
        "log": str(HERE / "logs" / f"camp-{name}.log"),
        "lib_dirs": [str(engine.parent)],
        "port": port,
        "parallel": batch or 1,
        "gpu": 0,
        "gpus_asked": True,
        "drafting": "mtp" if mtp else "off",
    }
    if env:
        cfg["env"] = env
    p = HERE / "configs" / f"camp-{name}.json"
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    return p
