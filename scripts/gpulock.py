"""GPU lock for the Qwen4 research swarm.

One physical GPU, seven agents. This is the single serialisation point for benchmark runs.

Usage from an agent's script:
    from gpulock import gpu
    with gpu("alpha"):
        ... run engine / server ...

Rules enforced here: only one holder at a time, stale locks (>45 min) are broken with a warning,
and the lock is always released even when the body raises.
"""
from __future__ import annotations

import contextlib
import json
import os
import subprocess
import time
from pathlib import Path

ROOT = Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench"))
LOCK = ROOT / "runs" / "GPU-LOCK"
STALE_S = 45 * 60


def _pid_alive(pid: int) -> bool:
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                             capture_output=True, text=True, timeout=10).stdout
        return str(pid) in out
    except Exception:
        return True


def held() -> dict | None:
    if not LOCK.exists():
        return None
    try:
        return json.loads(LOCK.read_text(encoding="utf-8"))
    except Exception:
        return {"agent": "unknown", "pid": 0, "since": 0}


def _engine_pids() -> list[int]:
    """Any strata.exe currently running. A GPU workload exists if this is non-empty."""
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq strata.exe", "/NH"],
                             capture_output=True, text=True, timeout=10).stdout
        pids = []
        for line in out.splitlines():
            parts = line.split()
            if parts and parts[0].lower() == "strata.exe" and len(parts) > 1:
                try:
                    pids.append(int(parts[1]))
                except ValueError:
                    pass
        return pids
    except Exception:
        return []


def assert_exclusive(agent: str) -> None:
    """Refuse to start a GPU run when someone else's engine is alive.

    This is the guard that was missing: a benchmark that runs while another agent's engine is
    resident measures a contaminated GPU. Call this immediately before launching strata.exe.
    """
    h = held()
    mine = os.getpid()
    others = [p for p in _engine_pids() if h is None or h.get("pid") != mine]
    if h and h.get("pid") != mine:
        raise RuntimeError(
            f"[gpulock] refusing to run: {h.get('agent')} holds the lock "
            f"({(time.time()-(h.get('since') or 0))/60:.1f} min). Take the lock first.")
    if others:
        raise RuntimeError(
            f"[gpulock] refusing to run: {len(others)} strata.exe process(es) already alive "
            f"(pids {others}). Another agent's workload is resident and would contaminate "
            f"this measurement. Wait for it to exit, or take the lock and let it finish.")


@contextlib.contextmanager
def gpu(agent: str, timeout_s: int = 3600, poll_s: int = 15):
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + timeout_s
    while True:
        h = held()
        if h is None:
            break
        age = time.time() - (h.get("since") or 0)
        if age > STALE_S or (h.get("pid") and not _pid_alive(int(h["pid"]))):
            print(f"[gpulock] breaking stale lock from {h.get('agent')} "
                  f"(age {age/60:.0f} min)", flush=True)
            LOCK.unlink(missing_ok=True)
            continue
        if time.time() > deadline:
            raise TimeoutError(f"GPU lock held by {h.get('agent')} for {age/60:.0f} min; "
                               f"gave up waiting")
        print(f"[gpulock] waiting: {h.get('agent')} holds it "
              f"({age/60:.1f} min)", flush=True)
        time.sleep(poll_s)

    payload = {"agent": agent, "pid": os.getpid(), "since": time.time(),
               "host": "rtx4090-laptop"}
    LOCK.write_text(json.dumps(payload), encoding="utf-8")
    print(f"[gpulock] acquired by {agent}", flush=True)
    try:
        yield payload
    finally:
        # Release must never hang or raise: a holder that finished its work but got stuck here
        # blocks every other agent. Plain unlink, no re-read, no json parse.
        try:
            LOCK.unlink(missing_ok=True)
            print(f"[gpulock] released by {agent}", flush=True)
        except OSError:
            pass


def status() -> str:
    h = held()
    if not h:
        return "free"
    age = time.time() - (h.get("since") or 0)
    return f"{h.get('agent')} ({age/60:.1f} min)"


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "status":
        print(status())
    elif len(sys.argv) > 1 and sys.argv[1] == "break":
        LOCK.unlink(missing_ok=True)
        print("lock cleared")
    else:
        print("usage: python gpulock.py [status|break]")
