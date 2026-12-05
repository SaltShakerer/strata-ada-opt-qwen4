"""Start the campaign's Strata control server (OpenAI-compatible HTTP API) for a named profile.

Used by the quality suite (`quality.py --auto-server <profile>`) and usable standalone:

    python serve.py --profile fp16_filled --ctx 8192 --port 9411
    # prints: READY url=http://127.0.0.1:9411/v1 model=qwen4-delta-fp16_filled
    # then stays up until Ctrl+C / the parent terminates it.

The control server is the campaign's own `control/serve/server.py`, started with
`--engine strata` (the default is a mock engine) and a config whose `arch` is
`qwen4exp_q4_lite`. It applies the pack's chat template and detokenizes the engine's ids, which
is exactly what a fair chat-quality comparison needs.
"""
from __future__ import annotations

import argparse
import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

CONTROL = common.HERE / "control"
SERVER = CONTROL / "serve" / "server.py"
PY = sys.executable


def free_port(start=9400, end=9500) -> int:
    for p in range(start, end):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise RuntimeError("no free port in range")


def get(url, timeout=5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


def write_config(profile: str, port: int, ctx: int, batch: int | None,
                 reserve: str | None = None, prefill: int = 4096) -> Path:
    prof = common.PROFILES[profile]
    args = common.engine_args(ctx=ctx, prof=prof, reserve=reserve, prefill=prefill, batch=batch)
    # RAM is tight on this box (the pinned expert arena needs 10.67 GiB): cap the serve-side
    # prompt/conversation caches so a long-context run cannot park gigabytes of checkpoints.
    args += ["--prompt-cache", "4", "--conversation-cache-mib", "1024"]
    name = f"delta-{profile}" + (f"-b{batch}" if batch else "")
    cfg = {
        "exe": str(common.CAMPAIGN_ENGINE),
        "args": args,
        "cwd": str(common.CAMPAIGN_ENGINE.parent),
        "tokenizer": str(common.TOKENIZER),
        "model_name": f"qwen4-{name}",
        "arch": "qwen4exp_q4_lite",
        "log": str(common.RAW / f"serve-{name}.log"),
        "lib_dirs": [str(common.CAMPAIGN_ENGINE.parent)],
        "port": port,
        "parallel": batch or 1,
        "gpu": 0,
        "gpus_asked": True,
        "drafting": "mtp" if prof.get("mtp") else "off",
    }
    p = common.WORK / f"serve-{name}.json"
    p.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    return p


class ServerHandle:
    def __init__(self, profile, port, ctx, batch, cfg_path):
        self.profile = profile
        self.port = port
        self.ctx = ctx
        self.batch = batch
        self.cfg_path = cfg_path
        self.proc = None
        self.logf = None
        self.url = f"http://127.0.0.1:{port}/v1"
        self.model = None

    def start(self, ready_timeout=600):
        out_log = common.RAW / f"control-{self.cfg_path.stem}.stdout.log"
        self.logf = open(out_log, "w", encoding="utf-8")
        cmd = [PY, str(SERVER), "--engine", "strata", "--config", str(self.cfg_path),
               "--port", str(self.port)]
        self.proc = subprocess.Popen(cmd, stdout=self.logf, stderr=subprocess.STDOUT,
                                     cwd=str(CONTROL))
        t0 = time.time()
        while time.time() - t0 < ready_timeout:
            h = get(f"http://127.0.0.1:{self.port}/health", 2)
            if h:
                if str(h.get("family", "")).lower() not in ("qwen4", ""):
                    raise RuntimeError(f"health family is {h.get('family')!r}, not qwen4")
                m = get(f"http://127.0.0.1:{self.port}/v1/models", 5) or {}
                self.model = (m.get("data") or [{}])[0].get("id")
                return self
            if self.proc.poll() is not None:
                raise RuntimeError(f"control server exited rc={self.proc.returncode}; "
                                   f"see {out_log}")
            time.sleep(1.0)
        raise TimeoutError(f"server not ready in {ready_timeout}s; see {out_log}")

    def stop(self):
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self.logf:
            self.logf.close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()


def start(profile: str, port: int | None = None, ctx: int = 8192, batch: int | None = None,
          ready_timeout: int = 600) -> ServerHandle:
    port = port or free_port()
    cfg = write_config(profile, port, ctx, batch)
    return ServerHandle(profile, port, ctx, batch, cfg).start(ready_timeout)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", default="fp16_auto", choices=sorted(common.PROFILES))
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--batch", type=int, default=None)
    ap.add_argument("--port", type=int, default=None)
    ap.add_argument("--ready-timeout", type=int, default=600)
    args = ap.parse_args(argv)
    port = args.port or free_port()
    cfg = write_config(args.profile, port, args.ctx, args.batch)
    h = ServerHandle(args.profile, port, args.ctx, args.batch, cfg)
    h.start(args.ready_timeout)
    print(f"READY url={h.url} model={h.model} profile={args.profile} ctx={args.ctx}",
          flush=True)
    try:
        while True:
            time.sleep(5)
            if h.proc.poll() is not None:
                print(f"server exited rc={h.proc.returncode}", flush=True)
                return 1
    except KeyboardInterrupt:
        pass
    finally:
        h.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
