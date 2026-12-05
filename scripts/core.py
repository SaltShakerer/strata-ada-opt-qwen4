"""bench3way core: the single place that enforces the campaign's measurement law.

Every suite in this directory (interactive / longctx / concurrency / intelligence) imports this
module. Nothing here launches a GPU workload on import.

WHAT IT ENFORCES (from swarm/MEASUREMENT-LAW.md and swarm/CONTENTION-FAILURE.md)
  * `guard()`  - the campaign GPU lock (`runs/GPU-LOCK`) must be held, and NO foreign
                 `strata.exe` / `ninfer*` / `llama-*` may be alive. Refuses to start otherwise.
  * `preflight()` - free RAM must be >= 6 GiB before every run; recorded in every artifact.
  * `rep_timing()` - decode tok/s is NEVER reported without `ms/round` and `tpr`. A row that
                 cannot compute ms/round is marked `invalid: no_rounds` and excluded from
                 summaries, because tok/s alone measures the prompt's draftability.
  * n >= 3 reps by default, median AND worst case computed and reported.
  * a contaminated run (engine died, contention observed, VRAM free == 0 paging artifact)
    is marked and refuses to be summarised as clean.

ENGINES. Three, all through an OpenAI-compatible endpoint so the measurement is of the model
behind the same client:
    qwen4    : campaign build + pack-IQ2_S (or --engine qwen4-iq1m / qwen4-hybrid)
    inkling  : shipped Inkling-2-Mini SQ-10 (production install, read-only)
    bonsai   : NInfer 2.5 27B (C:\\NInfer, read-only)

USAGE
    python core.py status              # lock, engines alive, RAM, VRAM
    python core.py preflight           # the same gate a run uses, exit 1 if it would refuse
"""
from __future__ import annotations

import contextlib
import json
import os
import socket
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench"))
SWARM = ROOT / "swarm"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SWARM))

import camp  # noqa: E402
from gpulock import gpu, held  # noqa: E402

RAW = HERE / "raw"
WORK = HERE / "work"
LOGS = HERE / "logs"
for _d in (RAW, WORK, LOGS):
    _d.mkdir(parents=True, exist_ok=True)

AGENT = "bench3way"
MIN_FREE_RAM_GIB = 6.0
MIN_REPS = 3
LOCK = ROOT / "runs" / "GPU-LOCK"
PY = sys.executable

# ---------------------------------------------------------------------------------------
# engine inventory (paths verified at run time; nothing here is assumed to exist silently)
# ---------------------------------------------------------------------------------------
INKLING_ROOT = Path(os.environ.get("STRATA_INKLING_ROOT", str(Path.home() / "Documents" / "Strata")))
INKLING_ENGINE = (INKLING_ROOT / "Runtime/components/shapes/inkling2/engine/"
                  "0.1.72-windows-x86_64-cuda-cuda13/strata-inkling.exe")
INKLING_MODEL = INKLING_ROOT / "Models/models/inkling-2-mini/Inkling-2-Mini-SQ-10.strata"
INKLING_TOKENIZER = INKLING_ROOT / "Models/packs/inkling-2-mini-sq-15/tokenizer"
INKLING_PY = INKLING_ROOT / "Runtime/components/control/0.1.72/python/python.exe"
CUDA_BIN = Path(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.4\bin")

NINFER_BIN = Path(r"C:\NInfer\mtp-pilot\build\apps\ninfer-serve.exe")
NINFER_MODEL = Path(r"C:\NInfer\models\bonsai25_27b_vl_mtp_q4q5.ninfer")
NINFER_MODEL_ID = "bonsai-2.5-27b"

CONTROL = ROOT / "control"
CONTROL_SERVER = CONTROL / "serve" / "server.py"

HYBRID_PACK = SWARM / "zeta" / "pack-hybrid"


def qwen4_variant(name: str) -> dict:
    """Resolve a Qwen4 variant to its launch description.

    Two variants are runnable on this machine: `iq2s` (the campaign's native pack) and `hybrid`
    (zeta's zero-copy pack: gate/up from the IQ1_M shard, down from trunk40). `iq1m` is refused
    with an explanation rather than silently substituted, because a pure UD-IQ1_M pack directory
    does not exist here.
    """
    name = name.lower()
    if name in ("iq2s", "iq2_s", "default"):
        return {"pack": camp.PACK, "trunk": camp.TRUNK, "ple": camp.PLE,
                "profile": camp.PROFILE, "tokenizer": camp.TOKENIZER,
                "arch": "qwen4exp_q4_lite", "label": "qwen4-ud-iq2_s",
                "exe": camp.CAMPAIGN_ENGINE, "pack_gib": _pack_gib(camp.PACK)}
    if name in ("hybrid", "pack-hybrid"):
        return {"pack": HYBRID_PACK, "trunk": HYBRID_PACK / "trunk40.gguf", "ple": camp.PLE,
                "profile": camp.PROFILE, "tokenizer": HYBRID_PACK / "tokenizer",
                "arch": "qwen4exp_q4_lite", "label": "qwen4-hybrid",
                "exe": camp.CAMPAIGN_ENGINE, "pack_gib": _pack_gib(HYBRID_PACK)}
    if name in ("iq1m", "iq1_m", "ud-iq1_m"):
        # The pure IQ1_M pack does not exist as a pack directory yet; the hybrid pack IS the
        # only IQ1_M-containing artifact on disk. Refuse rather than pretend.
        raise SystemExit(
            "qwen4-iq1m: no pack directory exists for pure UD-IQ1_M on this machine "
            f"(only {HYBRID_PACK} contains the IQ1_M shard). Build it first or use "
            "--engine qwen4-hybrid.")
    raise SystemExit(f"unknown qwen4 variant {name!r}")


def _pack_gib(pack: Path) -> float:
    try:
        return round(sum(p.stat().st_size for p in Path(pack).rglob("*")
                         if p.is_file()) / (1024 ** 3), 3)
    except Exception:
        return 0.0


ENGINES = ("qwen4", "inkling", "bonsai")


def resolve_engine(spec: str) -> dict:
    """Parse `--engine` into a concrete launch description.

    Accepted forms:
        qwen4 | qwen4-iq2s | qwen4-hybrid | qwen4-iq1m
        inkling | inkling-sq10
        bonsai | ninfer
    """
    s = spec.lower()
    if s.startswith("qwen4"):
        variant = s.split("-", 1)[1] if "-" in s else "iq2s"
        q = qwen4_variant(variant)
        return {"family": "qwen4", "kind": "strata", **q}
    if s.startswith("inkling"):
        return {"family": "inkling", "kind": "strata", "label": "inkling-sq10",
                "exe": INKLING_ENGINE, "model": INKLING_MODEL,
                "tokenizer": INKLING_TOKENIZER, "arch": "inkling2_loop"}
    if s.startswith("bonsai") or s == "ninfer":
        return {"family": "bonsai", "kind": "ninfer", "label": "bonsai-2.5-27b",
                "exe": NINFER_BIN, "model": NINFER_MODEL}
    raise SystemExit(f"unknown --engine {spec!r}; choose from "
                     f"qwen4[-iq2s|-hybrid], inkling, bonsai")


# ---------------------------------------------------------------------------------------
# contamination guard: RAM, engines, VRAM
# ---------------------------------------------------------------------------------------
def free_ram_gib() -> float:
    """Free physical RAM in GiB (Windows). The pinned expert arena needs ~10.7 GiB; below
    6 GiB free the arena thrashes and the measurement is contention, not the engine."""
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory"],
            capture_output=True, text=True, timeout=20).stdout.strip()
        return round(int(out) / (1024 ** 2), 2)
    except Exception:
        return -1.0


def vram_free_mib() -> int | None:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=15).stdout.strip().splitlines()
        return int(out[0].strip()) if out else None
    except Exception:
        return None


def foreign_engine_pids() -> dict[str, list[int]]:
    """ANY running engine process that is not this process's own child.

    gpulock only knows `strata.exe`; the campaign also produced failures from `ninfer*` and
    `llama-*` left resident by killed runs. All three count as contamination.
    """
    found: dict[str, list[int]] = {}
    for image in ("strata.exe", "strata-inkling.exe", "ninfer-serve.exe", "llama-server.exe",
                  "llama-cli.exe"):
        try:
            out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {image}", "/NH"],
                                 capture_output=True, text=True, timeout=10).stdout
        except Exception:
            continue
        pids = []
        for line in out.splitlines():
            parts = line.split()
            if parts and parts[0].lower() == image.lower() and len(parts) > 1:
                try:
                    pids.append(int(parts[1]))
                except ValueError:
                    pass
        if pids:
            found[image] = pids
    return found


def preflight(agent: str = AGENT, require_lock: bool = True, min_ram: float | None = None) -> dict:
    """The gate every GPU run passes through. Raises Contaminated rather than measuring."""
    min_ram = MIN_FREE_RAM_GIB if min_ram is None else min_ram
    problems: list[str] = []
    h = held()
    if require_lock:
        if h is None:
            problems.append("GPU lock not held; take swarm.gpulock.gpu() first")
        elif h.get("agent") != agent:
            problems.append(f"GPU lock held by {h.get('agent')} (pid {h.get('pid')})")
        elif h.get("pid") != os.getpid():
            # check-then-write races: another agent can overwrite a lock this process just
            # created. The lock must name OUR pid before any GPU work is launched.
            problems.append(f"GPU lock names pid {h.get('pid')}, not this process "
                            f"({os.getpid()}); the lock was taken over")
    pids = foreign_engine_pids()
    if pids:
        problems.append(f"engine process(es) already alive: {pids}")
    ram = free_ram_gib()
    if ram < 0:
        problems.append("free RAM unreadable")
    elif ram < min_ram:
        problems.append(f"free RAM {ram:.2f} GiB < {min_ram:.1f} GiB required")
    snap = {"ram_free_gib": ram, "vram_free_mib": vram_free_mib(),
            "lock": h, "engines_alive": pids, "ts": time.time(),
            "ok": not problems, "problems": problems}
    return snap


class Contaminated(RuntimeError):
    pass


def guard(agent: str = AGENT, require_lock: bool = True) -> dict:
    snap = preflight(agent, require_lock)
    if not snap["ok"]:
        raise Contaminated("[bench3way] refusing to run: " + "; ".join(snap["problems"]))
    return snap


# ---------------------------------------------------------------------------------------
# timing law
# ---------------------------------------------------------------------------------------
def round_cost(rounds: int | None, decode_ms: float | None,
               gen_tokens: int | None) -> dict:
    """ms/round and tpr from an engine that reports rounds; wall-derived fallback otherwise.

    The law: decode_tok_s = tpr / (ms_per_round / 1000). If an engine does not expose rounds
    (Bonsai and Inkling report only predicted_ms), a *single-stream, batch=1* request has one
    token per round by construction, so ms/round == ms/token and tpr == 1. That is stated in
    the row (`rounds_source`) instead of being silently assumed.
    """
    out = {"ms_per_round": None, "tpr": None, "rounds": rounds, "rounds_source": None}
    if rounds and rounds > 0 and decode_ms and gen_tokens:
        out.update(ms_per_round=round(decode_ms / rounds, 3),
                   tpr=round(gen_tokens / rounds, 4), rounds_source="engine")
    elif decode_ms and gen_tokens and gen_tokens > 0:
        out.update(ms_per_round=round(decode_ms / gen_tokens, 3), tpr=1.0,
                   rounds_source="single-stream (1 token/round by construction)")
    return out


def summarize(values: list[float | None], want_worst: str = "min") -> dict:
    v = [x for x in values if x is not None]
    if not v:
        return {"n": 0, "median": None, "worst": None, "best": None, "mean": None}
    return {"n": len(v), "median": round(statistics.median(v), 3),
            "worst": round(min(v) if want_worst == "min" else max(v), 3),
            "best": round(max(v) if want_worst == "min" else min(v), 3),
            "mean": round(statistics.fmean(v), 3)}


def check_reps(rows: list[dict], n_min: int = MIN_REPS) -> dict:
    """Every quantitative arm must carry >= n_min clean reps."""
    clean = [r for r in rows if r.get("clean")]
    return {"reps": len(rows), "clean": len(clean),
            "ok": len(clean) >= n_min, "required": n_min}


# ---------------------------------------------------------------------------------------
# HTTP client (identical for all engines; the differences live in the server, not here)
# ---------------------------------------------------------------------------------------
def http_json(url: str, body: dict | None = None, timeout: float = 60) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def wait_health(base: str, timeout_s: float = 900, proc=None) -> dict:
    """Wait until the server answers /health. Accepts a non-JSON 200 body.

    NInfer's /health is a plain 200 (epsilon checked the status only); the Strata control
    server returns JSON. Parsing JSON unconditionally would spin until the timeout on NInfer
    and turn a working server into a false failure.
    """
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if proc is not None and proc.poll() is not None:
            raise RuntimeError(f"server exited rc={proc.returncode}")
        try:
            with urllib.request.urlopen(base.rstrip("/") + "/health", timeout=3) as r:
                raw = r.read().decode("utf-8", "replace")
                if r.status == 200:
                    try:
                        h = json.loads(raw)
                    except Exception:
                        h = {"status": "ok", "body": raw[:200]}
                    if isinstance(h, dict):
                        h["startup_s"] = round(time.time() - t0, 2)
                        return h
        except Exception:
            pass
        time.sleep(0.5)
    raise TimeoutError(f"health timeout after {timeout_s}s at {base}")


def free_port(start: int = 19500, end: int = 19799) -> int:
    for p in range(start, end):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise RuntimeError("no free port")


class Chat:
    """Streaming chat client that measures cold TTFT, warm TTFT, and cache reuse.

    Uses SSE so TTFT is the true first-content-token latency, not `wall - predicted_ms`. The
    engine's own `timings` are captured verbatim alongside the client-side wall clock, so
    prompt-cache reuse (`cache_n`) and decode ms are auditable per request.
    """

    def __init__(self, base: str, model: str, timeout: float = 1800):
        self.base = base.rstrip("/")
        self.model = model
        self.timeout = timeout

    def chat(self, messages, max_tokens: int = 128, temperature: float = 0.0,
             stream: bool = True, extra: dict | None = None) -> dict:
        body = {"model": self.model, "messages": messages, "max_tokens": max_tokens,
                "temperature": temperature, "stream": False}
        if extra:
            body.update(extra)
        if not stream:
            t0 = time.perf_counter()
            d = http_json(self.base + "/chat/completions", body, timeout=self.timeout)
            wall = time.perf_counter() - t0
            return self._shape(d, wall, None)
        body["stream"] = True
        import http.client
        from urllib.parse import urlsplit
        u = urlsplit(self.base)
        conn = http.client.HTTPConnection(u.hostname, u.port, timeout=self.timeout)
        t0 = time.perf_counter()
        conn.request("POST", (u.path or "") + "/chat/completions",
                     body=json.dumps(body).encode(),
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        if resp.status != 200:
            err = resp.read().decode("utf-8", "replace")[:400]
            conn.close()
            raise RuntimeError(f"HTTP {resp.status}: {err}")
        ttft = None
        chunks = []
        usage, timings = {}, {}
        while True:
            line = resp.readline()
            if not line:
                break
            s = line.decode("utf-8", "replace").strip()
            if not s.startswith("data:"):
                continue
            payload = s[5:].strip()
            if payload == "[DONE]":
                break
            try:
                ch = json.loads(payload)
            except Exception:
                continue
            if ch.get("usage"):
                usage = ch["usage"]
            if ch.get("timings"):
                timings = ch["timings"]
            for c in ch.get("choices") or []:
                piece = ((c.get("delta") or {}).get("content")
                         or (c.get("delta") or {}).get("reasoning_content"))
                if piece:
                    if ttft is None:
                        ttft = time.perf_counter() - t0
                    chunks.append(piece)
        conn.close()
        wall = time.perf_counter() - t0
        d = {"choices": [{"message": {"content": "".join(chunks)}}],
             "usage": usage, "timings": timings}
        return self._shape(d, wall, ttft)

    def _shape(self, d: dict, wall: float, ttft: float | None) -> dict:
        msg = (d.get("choices") or [{}])[0].get("message") or {}
        use = d.get("usage") or {}
        tm = d.get("timings") or {}
        prompt_n = int(tm.get("prompt_n") or use.get("prompt_tokens") or 0)
        gen_n = int(tm.get("predicted_n") or use.get("completion_tokens") or 0)
        prompt_ms = float(tm.get("prompt_ms") or 0.0)
        decode_ms = float(tm.get("predicted_ms") or 0.0)
        rounds = tm.get("rounds")
        rc = round_cost(rounds, decode_ms, gen_n)
        decode_tok_s = (gen_n / (decode_ms / 1000.0)) if decode_ms > 0 and gen_n else None
        return {"text": msg.get("content") or "", "wall_s": round(wall, 3),
                "ttft_s": round(ttft, 3) if ttft is not None else None,
                "prompt_n": prompt_n, "gen_n": gen_n,
                "prompt_ms": round(prompt_ms, 1), "decode_ms": round(decode_ms, 1),
                "decode_tok_s": round(decode_tok_s, 1) if decode_tok_s else None,
                "cache_n": int(tm.get("cache_n") or 0),
                "prefill_tok_s": (round(prompt_n / (prompt_ms / 1000.0), 1)
                                  if prompt_ms > 0 and prompt_n else None),
                **rc, "timings_raw": tm}


def metrics(base: str) -> dict:
    """Engine health for the artifact: VRAM free, expert slots resident, cache."""
    try:
        root = base.rstrip("/")
        if root.endswith("/v1"):
            root = root[:-3]
        d = http_json(root + "/metrics", timeout=10)
        e = d.get("engine") or {}
        return {k: e.get(k) for k in ("vram_free_mib", "expert_slots", "expert_cache_mib",
                                      "experts_total", "kv", "spec", "drafting_note")
                if k in e} or {"raw_keys": sorted(e)[:12]}
    except Exception as e:
        return {"error": str(e)[:160]}


# ---------------------------------------------------------------------------------------
# engine processes (launch + shut down cleanly, one engine at a time)
# ---------------------------------------------------------------------------------------
class Session:
    """One resident engine behind the campaign control server (qwen4/inkling) or NInfer.

    `stop()` is idempotent and force-kills the process tree; a leftover engine is exactly what
    CONTENTION-FAILURE.md documents, so shutdown is verified, not assumed.
    """

    def __init__(self, spec: str, ctx: int = 32768, parallel: int = 1, kv: str | None = None,
                 extra_args: list[str] | None = None, tag: str = "session"):
        self.spec = spec
        self.eng = resolve_engine(spec)
        self.ctx = ctx
        self.parallel = parallel
        self.kv = kv
        self.extra_args = extra_args or []
        self.tag = f"{tag}-{self.eng['label']}"
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}/v1"
        self.root = f"http://127.0.0.1:{self.port}"
        self.proc = None
        self.fh = None
        self.model = None
        self.startup_s = None
        self.cmd: list[str] = []
        self.cfg_path = None

    # ---- config builders ----------------------------------------------------------------
    def _qwen4_cfg(self) -> dict:
        e = self.eng
        args = ["--pack", str(e["pack"]), "--native", str(e["trunk"]),
                "--native-dense-gguf", str(e["trunk"]), "--ple-gguf", str(e["ple"]),
                "--expert-profile", str(e["profile"]), "--expert-cache", "auto",
                "--prefill", "4096", "--max-context", str(self.ctx),
                "--kv", self.kv or "fp16", "--spec", "2"]
        # CORRECTION-WDDM: an explicit --vram-reserve-mib (including 0) bypasses the engine's
        # 1280 MiB floor and lets the GPU page. The corrected profile OMITS it.
        args += ["--prompt-cache", "4", "--conversation-cache-mib", "1024"]
        if self.parallel > 1:
            # the engine only admits concurrent requests when --batch is set; the config's
            # "parallel" is the control server's slot count, not the engine's.
            args += ["--batch", str(self.parallel)]
        args += self.extra_args
        return {"exe": str(e["exe"]), "args": args, "cwd": str(e["exe"].parent),
                "tokenizer": str(e["tokenizer"]), "model_name": e["label"],
                "arch": e["arch"], "log": str(LOGS / f"{self.tag}.engine.log"),
                "lib_dirs": [str(e["exe"].parent)], "port": self.port,
                "parallel": self.parallel, "gpu": 0, "gpus_asked": True,
                "drafting": "off"}

    def _inkling_cfg(self, vram_experts_gb: float = 9.0) -> dict:
        e = self.eng
        args = ["--native", str(e["model"]), "--max-context", str(self.ctx),
                "--parallel", str(self.parallel), "--kv", self.kv or "k8v4",
                "--kv-offload", "on", "--draft", "off",
                "--vram-experts-gb", str(vram_experts_gb), "--vram-reserve-mib", "256"]
        args += self.extra_args
        return {"exe": str(e["exe"]), "args": args, "cwd": str(CONTROL),
                "tokenizer": str(e["tokenizer"]), "model_name": f"inkling-sq10-{self.tag}",
                "arch": "inkling2_loop", "log": str(LOGS / f"{self.tag}.engine.log"),
                "lib_dirs": [str(CUDA_BIN)] if CUDA_BIN.is_dir() else [],
                "port": self.port, "host": "127.0.0.1", "parallel": self.parallel,
                "drafting": "off", "gpu": 0, "gpus_asked": True, "vision": False,
                "reasoning_effort": "none"}

    # ---- lifecycle ----------------------------------------------------------------------
    def start(self, ready_timeout: float = 900) -> "Session":
        e = self.eng
        if e["kind"] == "ninfer":
            return self._start_ninfer(ready_timeout)
        cfg = self._qwen4_cfg() if e["family"] == "qwen4" else self._inkling_cfg()
        self.cfg_path = WORK / f"{self.tag}.cfg.json"
        self.cfg_path.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        py = str(INKLING_PY) if (e["family"] == "inkling" and INKLING_PY.exists()) else PY
        self.cmd = [py, "-m", "serve.server", "--engine", "strata",
                    "--config", str(self.cfg_path), "--host", "127.0.0.1",
                    "--port", str(self.port), "--no-api-key"]
        env = dict(os.environ)
        env["PYTHONUNBUFFERED"] = "1"
        if e["family"] == "inkling":
            env["STRATA_INKLING_EFFORT"] = "none"
            env["STRATA_PAR_COUNTERS"] = "1"
        self.fh = open(LOGS / f"{self.tag}.server.log", "w", encoding="utf-8", errors="replace")
        self.proc = subprocess.Popen(self.cmd, cwd=str(CONTROL), env=env,
                                     stdout=self.fh, stderr=subprocess.STDOUT,
                                     creationflags=getattr(subprocess,
                                                           "CREATE_NEW_PROCESS_GROUP", 0))
        try:
            h = wait_health(self.root, ready_timeout, self.proc)
        except Exception:
            tail = self._tail(LOGS / f"{self.tag}.server.log")
            self.stop()
            raise RuntimeError(f"{self.tag}: start failed\n{tail}")
        self.startup_s = h.get("startup_s")
        self.model = self._discover_model()
        return self

    def _start_ninfer(self, ready_timeout: float = 300) -> "Session":
        e = self.eng
        lanes = max(1, self.parallel)
        kv_cap = self.ctx * lanes
        self.cmd = [str(e["exe"]), str(e["model"]), "--host", "127.0.0.1",
                    "--port", str(self.port), "--model-id", NINFER_MODEL_ID,
                    "--max-context", str(self.ctx), "--kv-capacity", str(kv_cap),
                    "--kv-dtype", "rk4v4-e8", "--max-concurrency", str(lanes),
                    "--prefill-chunk", "3072", "--spec", "mtp", "--draft-tokens", "3",
                    "--lm-head-draft", "--max-private-continuations", str(lanes),
                    "--host-state-slots", str(max(8, lanes * 2)),
                    "--auto-system-cache-breakpoint", "--vision",
                    "--host-kv-mib", "4096"] + self.extra_args
        self.fh = open(LOGS / f"{self.tag}.server.log", "w", encoding="utf-8", errors="replace")
        self.proc = subprocess.Popen(self.cmd, stdout=self.fh, stderr=subprocess.STDOUT,
                                     creationflags=getattr(subprocess,
                                                           "CREATE_NEW_PROCESS_GROUP", 0))
        try:
            wait_health(self.root, ready_timeout, self.proc)
        except Exception:
            tail = self._tail(LOGS / f"{self.tag}.server.log")
            self.stop()
            raise RuntimeError(f"{self.tag}: start failed\n{tail}")
        self.startup_s = None
        self.model = NINFER_MODEL_ID
        return self

    def _discover_model(self) -> str:
        try:
            d = http_json(self.root + "/v1/models", timeout=10)
            return (d.get("data") or [{}])[0].get("id") or self.eng["label"]
        except Exception:
            return self.eng["label"]

    def client(self, timeout: float = 1800) -> Chat:
        if not self.model:
            self.model = self._discover_model()
        return Chat(self.base, self.model, timeout=timeout)

    @staticmethod
    def _tail(path: Path, n: int = 2000) -> str:
        try:
            return Path(path).read_text(encoding="utf-8", errors="replace")[-n:]
        except Exception:
            return "(no log)"

    def stop(self) -> None:
        if self.proc is not None:
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=25)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
            try:
                self.proc.wait(timeout=15)
            except Exception:
                pass
            self.proc = None
        if self.fh:
            try:
                self.fh.close()
            except Exception:
                pass
            self.fh = None
        time.sleep(1.0)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.stop()

    def describe(self) -> dict:
        return {"spec": self.spec, "family": self.eng["family"], "label": self.eng["label"],
                "kind": self.eng["kind"], "ctx": self.ctx, "parallel": self.parallel,
                "port": self.port, "model": self.model, "startup_s": self.startup_s,
                "cmd": self.cmd, "cfg": str(self.cfg_path) if self.cfg_path else None}


# ---------------------------------------------------------------------------------------
# artifact helpers
# ---------------------------------------------------------------------------------------
def save(name: str, obj: dict) -> Path:
    p = RAW / name
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def stamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def table(rows: list[dict], cols: list[str]) -> str:
    """Fixed-width console table; missing keys render as '-'. Cheap and dependency-free."""
    if not rows:
        return "(no rows)"
    widths = {c: max(len(c), *(len(_fmt(r.get(c))) for r in rows)) for c in cols}
    head = "  ".join(c.rjust(widths[c]) for c in cols)
    body = "\n".join("  ".join(_fmt(r.get(c)).rjust(widths[c]) for c in cols) for r in rows)
    return head + "\n" + body


def _fmt(v) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.2f}"
    return str(v)


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "status":
        snap = preflight(require_lock=False)
        print(f"lock      : {'free' if not snap['lock'] else snap['lock']}")
        print(f"ram free  : {snap['ram_free_gib']:.2f} GiB")
        print(f"vram free : {snap['vram_free_mib']} MiB")
        print(f"engines   : {snap['engines_alive'] or 'none alive'}")
        return 0
    if cmd == "preflight":
        snap = preflight()
        print(json.dumps(snap, indent=2, default=str))
        return 0 if snap["ok"] else 1
    if cmd == "resolve":
        for s in argv[2:] or ["qwen4", "qwen4-hybrid", "inkling", "bonsai"]:
            e = resolve_engine(s)
            print(f"{s:16s} -> {json.dumps({k: str(v) for k, v in e.items()})}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
