"""Coding / arithmetic / reasoning / JSON / agentic quality suite (deterministic, checkable).

PURPOSE
  A single number (perplexity) cannot compare Qwen4 against Inkling or Bonsai. This suite asks
  the same 24 tasks of whatever model sits behind an OpenAI-compatible endpoint and grades the
  answers programmatically, so a score is reproducible and a regression is visible.

  Categories
    code_python   6 tasks: the reply is a Python function that is EXECUTED against cases.
    code_js       3 tasks: the reply is a JS function that is EXECUTED under node.
    arithmetic    5 tasks: exact numeric answer.
    reasoning     4 tasks: multi-step word problems with one exact numeric answer.
    json          4 tasks: the reply must parse as JSON and satisfy a structural check.
    agentic       2 tasks: 3-turn tool-calling style, text protocol (CALL/RESULT), graded on
                  the final answer. Fictional data forces both tool calls.

  Grading is by execution or exact extraction, never by a substring guess. Temperature 0 and
  seed 0; a model that ignores the seed still gets a deterministic decode at temperature 0.

FAIRNESS
  Every task uses the model's own chat template through the endpoint. Nothing is tuned to
  Qwen4: the same prompts, the same token budgets, the same checkers run for every model.

USAGE
  # endpoint already running
  python quality.py --base-url http://127.0.0.1:9411/v1 --model qwen4-delta-fp16_filled

  # start the campaign server for a profile, run, stop
  python quality.py --auto-server fp16_filled

  # subset / listing
  python quality.py --auto-server int8_auto --only code
  python quality.py --list

ARTIFACTS
  raw/quality-<model>-<timestamp>.json   every reply, tool trace, grade and timing
  raw/quality-<stamp>.log                auto-server control log

SECURITY NOTE
  Code tasks execute model-generated code locally. This harness runs them in a scratch
  directory with a timeout and a cleared PYTHONPATH/NODE_PATH, which is adequate for a research
  box but is NOT a sandbox. Do not point it at untrusted models on a machine you care about.
"""
from __future__ import annotations

import argparse
import atexit
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import ExitStack
from pathlib import Path

BENCH = Path(os.environ.get("STRATA_BENCH_ROOT", r"C:\Strata-Qwen4-Bench"))
sys.path.insert(0, str(BENCH / "swarm" / "delta"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


# ---------------------------------------------------------------------------------------
# endpoint client
# ---------------------------------------------------------------------------------------
class Client:
    def __init__(self, base_url: str, model: str, timeout: float = 900,
                 reasoning_effort: str | None = "off", extra_body: dict | None = None):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.reasoning_effort = reasoning_effort
        self.extra_body = extra_body or {}

    def chat(self, messages, max_tokens: int) -> dict:
        body = {"model": self.model, "messages": messages, "max_tokens": max_tokens,
                "temperature": 0, "seed": 0}
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        body.update(self.extra_body)
        req = urllib.request.Request(self.base_url + "/chat/completions",
                                     data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        msg = d["choices"][0].get("message") or {}
        tim = d.get("timings") or {}
        return {"text": msg.get("content") or "",
                "reasoning": msg.get("reasoning_content") or msg.get("reasoning") or "",
                "finish": d["choices"][0].get("finish_reason"),
                "usage": d.get("usage") or {},
                "timings": {k: tim.get(k) for k in ("prompt_n", "predicted_n",
                                                    "predicted_per_second")},
                "wall_s": round(time.time() - t0, 2)}


# ---------------------------------------------------------------------------------------
# extraction helpers
# ---------------------------------------------------------------------------------------
def extract_fence(reply: str, lang: str = "") -> str | None:
    if lang:
        m = re.search(r"```" + lang + r"\s*\n(.*?)```", reply, re.S | re.I)
        if m:
            return m.group(1)
    m = re.search(r"```[a-zA-Z0-9_+-]*\s*\n(.*?)```", reply, re.S)
    return m.group(1) if m else None


def extract_python(reply: str) -> str | None:
    code = extract_fence(reply, "python")
    if code is not None:
        return code.strip()
    code = extract_fence(reply)
    if code is not None and ("def " in code or "import " in code):
        return code.strip()
    idx = min([i for i in (reply.find("def "), reply.find("import ")) if i >= 0] or [-1])
    if idx >= 0:
        return reply[idx:].strip()
    return None


def extract_js(reply: str) -> str | None:
    code = extract_fence(reply, "javascript") or extract_fence(reply, "js")
    if code is not None:
        return code.strip()
    code = extract_fence(reply)
    if code is not None and "function" in code:
        return code.strip()
    idx = reply.find("function ")
    return reply[idx:].strip() if idx >= 0 else None


def _balanced_at(text: str, start: int):
    open_ch = text[start]
    close_ch = {"{": "}", "[": "]"}[open_ch]
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return None


def extract_json(reply: str):
    """Fenced JSON first, then a JSON value that starts the reply, then the first embedded one.

    Ordering matters: a reply that is an array of objects must not be read as its first object.
    """
    candidates = []
    code = extract_fence(reply, "json")
    if code is not None:
        candidates.append(code)
    stripped = reply.lstrip()
    if stripped[:1] in ("{", "["):
        off = len(reply) - len(stripped)
        candidates.append(_balanced_at(reply, off))
    for open_ch in ("{", "["):
        start = reply.find(open_ch)
        if start >= 0:
            candidates.append(_balanced_at(reply, start))
    for c in candidates:
        if not c:
            continue
        try:
            return json.loads(c)
        except Exception:
            continue
    return None


def find_number(reply: str, expect) -> bool:
    s = str(expect)
    # boundary on both sides, but allow a trailing sentence period while rejecting "84" inside
    # "84.5" for an expected 84.
    pat = r"(?<![\d.])" + re.escape(s) + r"(?!\d)(?!\.\d)"
    return re.search(pat, reply.replace(",", "")) is not None


# ---------------------------------------------------------------------------------------
# executable checkers
# ---------------------------------------------------------------------------------------
_PY_HARNESS = """import json
import solution

def _eq(got, want):
    if isinstance(want, float) or isinstance(got, float):
        try:
            return abs(float(got) - float(want)) <= 1e-6
        except Exception:
            return False
    return got == want

cases = __CASES__
out = []
for args, want in cases:
    try:
        got = solution.__FUNC__(*args)
    except Exception as e:
        out.append({"ok": False, "err": repr(e)[:200]})
        continue
    out.append({"ok": bool(_eq(got, want)), "got": repr(got)[:200]})
print("RESULT" + json.dumps(out))
"""

_JS_HARNESS = """const fs = require('fs');
const vm = require('vm');
const code = fs.readFileSync('solution.js', 'utf8');
const ctx = { console: { log() {} } };
vm.createContext(ctx);
vm.runInContext(code, ctx);
const cases = __CASES__;
function eq(a, b) {
  if (typeof b === 'number' || typeof a === 'number') return Math.abs(Number(a) - Number(b)) <= 1e-9;
  return JSON.stringify(a) === JSON.stringify(b);
}
const out = [];
for (const [args, want] of cases) {
  try {
    const got = ctx.__FUNC__(...args);
    out.push({ ok: eq(got, want), got: String(got).slice(0, 200) });
  } catch (e) {
    out.push({ ok: false, err: String(e).slice(0, 200) });
  }
}
console.log('RESULT' + JSON.stringify(out));
"""


def run_python(code: str, func: str, cases, timeout: float = 25) -> dict:
    if not code:
        return {"ok": False, "detail": "no code extracted"}
    tmp = Path(tempfile.mkdtemp(dir=common.WORK, prefix="py-"))
    (tmp / "solution.py").write_text(code, encoding="utf-8")
    harness = _PY_HARNESS.replace("__CASES__", repr(cases)).replace("__FUNC__", func)
    (tmp / "check.py").write_text(harness, encoding="utf-8")
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    try:
        p = subprocess.run([sys.executable, "check.py"], cwd=tmp, capture_output=True,
                           text=True, errors="replace", timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return {"ok": False, "detail": f"timeout {timeout}s"}
    out = (p.stdout or "") + (p.stderr or "")
    m = re.search(r"RESULT(\[.*\])", out, re.S)
    if not m:
        return {"ok": False, "detail": (out[-300:] or f"rc={p.returncode}")}
    try:
        res = json.loads(m.group(1))
    except Exception:
        return {"ok": False, "detail": "unparsable checker output"}
    failed = [r for r in res if not r.get("ok")]
    return {"ok": not failed, "detail": res if failed else f"{len(res)}/{len(res)} cases"}


def run_js(code: str, func: str, cases, timeout: float = 25) -> dict:
    if not code:
        return {"ok": False, "detail": "no code extracted"}
    node = "node"
    tmp = Path(tempfile.mkdtemp(dir=common.WORK, prefix="js-"))
    (tmp / "solution.js").write_text(code, encoding="utf-8")
    harness = _JS_HARNESS.replace("__CASES__", json.dumps(cases)).replace("__FUNC__", func)
    (tmp / "check.js").write_text(harness, encoding="utf-8")
    env = os.environ.copy()
    env.pop("NODE_PATH", None)
    try:
        p = subprocess.run([node, "check.js"], cwd=tmp, capture_output=True, text=True,
                           errors="replace", timeout=timeout, env=env)
    except FileNotFoundError:
        return {"ok": False, "skipped": True, "detail": "node not installed"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "detail": f"timeout {timeout}s"}
    out = (p.stdout or "") + (p.stderr or "")
    m = re.search(r"RESULT(\[.*\])", out, re.S)
    if not m:
        return {"ok": False, "detail": out[-300:] or f"rc={p.returncode}"}
    try:
        res = json.loads(m.group(1))
    except Exception:
        return {"ok": False, "detail": "unparsable checker output"}
    failed = [r for r in res if not r.get("ok")]
    return {"ok": not failed, "detail": res if failed else f"{len(res)}/{len(res)} cases"}


# ---------------------------------------------------------------------------------------
# task definitions
# ---------------------------------------------------------------------------------------
def T(id, category, prompt, check, max_tokens=400):
    return {"id": id, "category": category, "prompt": prompt, "check": check,
            "max_tokens": max_tokens, "kind": "single"}


def code_task(tid, lang, prompt, func, cases, max_tokens=600):
    def check(reply):
        if lang == "python":
            return run_python(extract_python(reply), func, cases)
        return run_js(extract_js(reply), func, cases)
    return T(tid, "code_python" if lang == "python" else "code_js", prompt, check, max_tokens)


TASKS = [
    # ---- Python code (executed) ----
    code_task("py_sum_even", "python",
              "Write a Python function `sum_even(nums)` that returns the sum of the even "
              "integers in a list. Return only the function inside one ```python block.",
              "sum_even", [([[1, 2, 3, 4]], 6), ([[-2, 0, 5]], -2), ([[]], 0),
                           ([[7, 9]], 0)]),
    code_task("py_reverse_words", "python",
              "Write a Python function `reverse_words(s)` that returns the words of the string "
              "in reverse order, separated by single spaces, with extra whitespace removed. "
              "Return only the function inside one ```python block.",
              "reverse_words", [(["the quick brown fox"], "fox brown quick the"),
                                (["  a   b  "], "b a"), ([""], "")]),
    code_task("py_fib", "python",
              "Write a Python function `fib(n)` returning the n-th Fibonacci number with "
              "fib(0)=0 and fib(1)=1. Return only the function inside one ```python block.",
              "fib", [([0], 0), ([1], 1), ([10], 55), ([20], 6765)]),
    code_task("py_count_vowels", "python",
              "Write a Python function `count_vowels(s)` that counts lowercase and uppercase "
              "vowels (a e i o u). Return only the function inside one ```python block.",
              "count_vowels", [(["hello"], 2), (["AEIOU"], 5), (["xyz"], 0)]),
    code_task("py_balanced", "python",
              "Write a Python function `is_balanced(s)` that returns True when every bracket "
              "in the string is properly matched and nested, for () [] and {}. Return only "
              "the function inside one ```python block.",
              "is_balanced", [(["()[]{}"], True), (["([)]"], False), ([""], True),
                              (["{[()]}"], True), (["("], False)]),
    code_task("py_median", "python",
              "Write a Python function `median(xs)` that returns the median of a non-empty "
              "list of numbers as a float. Return only the function inside one ```python block.",
              "median", [([[1, 3, 5]], 3.0), ([[4, 1, 2, 3]], 2.5), ([[7]], 7.0)]),

    # ---- JS code (executed) ----
    code_task("js_factorial", "js",
              "Write a JavaScript function `solve(n)` that returns n factorial for 0 <= n <= 12. "
              "Return only the function inside one ```javascript block.",
              "solve", [([0], 1), ([5], 120), ([12], 479001600)]),
    code_task("js_sum_squares", "js",
              "Write a JavaScript function `solve(n)` returning 1^2 + 2^2 + ... + n^2. "
              "Return only the function inside one ```javascript block.",
              "solve", [([1], 1), ([5], 55), ([10], 385)]),
    code_task("js_unique_sorted", "js",
              "Write a JavaScript function `solve(arr)` returning a new array with duplicates "
              "removed and the values sorted ascending. Return only the function inside one "
              "```javascript block.",
              "solve", [([[3, 1, 3, 2]], [1, 2, 3]), ([[]], []), ([[5, 5, 5]], [5])]),

    # ---- arithmetic (exact) ----
    T("arith_mul", "arithmetic", "Compute 37 * 24. Reply with the number only.", lambda r: {
        "ok": find_number(r, 888), "detail": r[:80]}),
    T("arith_div_add", "arithmetic", "Compute 1024 / 16 + 37. Reply with the number only.",
      lambda r: {"ok": find_number(r, 101), "detail": r[:80]}),
    T("arith_percent", "arithmetic", "What is 15% of 240? Reply with the number only.",
      lambda r: {"ok": find_number(r, 36), "detail": r[:80]}),
    T("arith_pow", "arithmetic", "Compute 7^3 - 14. Reply with the number only.",
      lambda r: {"ok": find_number(r, 329), "detail": r[:80]}),
    T("arith_expr", "arithmetic", "Compute (48 + 52) * 3 - 25. Reply with the number only.",
      lambda r: {"ok": find_number(r, 275), "detail": r[:80]}),

    # ---- multi-step reasoning ----
    T("reason_avg_speed", "reasoning",
      "A train travels 240 km in 3 hours, then 180 km in 2 hours. What is its average speed "
      "for the whole journey in km/h? Reply with the number only.",
      lambda r: {"ok": find_number(r, 84), "detail": r[:80]}, 500),
    T("reason_discount_tax", "reasoning",
      "A shirt costs 45 dollars. It is discounted by 20%, then 10% tax is added to the "
      "discounted price. What is the final price in dollars? Reply with the number only.",
      lambda r: {"ok": find_number(r, 39.6), "detail": r[:80]}, 500),
    T("reason_workers", "reasoning",
      "Five workers can finish a job in 12 days. At the same rate, how many days do eight "
      "workers need? Reply with the number only.",
      lambda r: {"ok": find_number(r, 7.5), "detail": r[:80]}, 500),
    T("reason_sequence", "reasoning",
      "The sequence is 2, 6, 12, 20, 30, ... What is the next term? Reply with the number only.",
      lambda r: {"ok": find_number(r, 42), "detail": r[:80]}, 500),

    # ---- JSON structured output ----
    T("json_person", "json",
      'Return ONLY a JSON object with exactly these keys: "name" (string), "age" (integer), '
      '"languages" (array of two strings). The person is Ada, aged 36, who uses Python and '
      'Rust. No prose, no code fence.',
      lambda r: _check_json(r, lambda d: isinstance(d, dict) and d.get("name") == "Ada"
                            and d.get("age") == 36 and isinstance(d.get("languages"), list)
                            and len(d["languages"]) == 2
                            and all(isinstance(x, str) for x in d["languages"]))),
    T("json_array", "json",
      'Return ONLY a JSON array of exactly 3 objects. Each object has "id" (integer 0, 1, 2), '
      '"ok" (boolean, true for id 0 and 2, false for id 1). No prose.',
      lambda r: _check_json(r, lambda d: isinstance(d, list) and len(d) == 3
                            and all(isinstance(x, dict) for x in d)
                            and [x.get("id") for x in d] == [0, 1, 2]
                            and [x.get("ok") for x in d] == [True, False, True])),
    T("json_nested", "json",
      'Return ONLY a JSON object: {"model": {"name": "qwen4", "layers": 40}, '
      '"quant": "IQ2_S"}. No prose.',
      lambda r: _check_json(r, lambda d: isinstance(d, dict)
                            and isinstance(d.get("model"), dict)
                            and d["model"].get("name") == "qwen4"
                            and d["model"].get("layers") == 40
                            and d.get("quant") == "IQ2_S")),
    T("json_extract", "json",
      'Extract the fields into JSON. Text: "Invoice INV-2291 was issued on 2026-03-14 for a '
      'total of 1287 dollars." Return ONLY {"invoice_id": string, "date": string, '
      '"total": integer}.',
      lambda r: _check_json(r, lambda d: isinstance(d, dict) and d.get("invoice_id") == "INV-2291"
                            and d.get("date") == "2026-03-14" and d.get("total") == 1287)),
]

# agentic tasks are separate because they own a 3-turn loop and local tools
AGENTIC_SYSTEM = (
    "You are an agent that must use the provided tools. To call a tool, reply with exactly one "
    "line of the form:\nCALL <tool_name> {\"<arg>\": <value>}\n"
    "The system will answer with a line starting RESULT followed by JSON. "
    "Do not invent values: call the tool and wait for the result. When you know the final "
    "answer, reply with it and nothing else. You have at most 3 assistant turns.")

AGENTIC = [
    {
        "id": "agentic_country_population",
        "category": "agentic",
        "prompt": ("What is the population of the capital of the country whose code is QX? "
                   "Use lookup_country first, then lookup_population with the capital it "
                   "returns."),
        "tools": {
            "lookup_country": {"QX": {"capital": "Velmora"}, "ZZ": {"capital": "Durnholt"}},
            "lookup_population": {"Velmora": {"population": 318442},
                                  "Durnholt": {"population": 91550}},
        },
        "expect": "318442",
        "max_tokens": 300,
    },
    {
        "id": "agentic_stock_value",
        "category": "agentic",
        "prompt": ("What is the total value of all units of SKU ZX-14 currently in stock "
                   "(unit price times quantity)? Use lookup_price and lookup_stock."),
        "tools": {
            "lookup_price": {"ZX-14": {"unit_price": 27}, "AB-02": {"unit_price": 14}},
            "lookup_stock": {"ZX-14": {"quantity": 340}, "AB-02": {"quantity": 90}},
        },
        "expect": "9180",
        "max_tokens": 300,
    },
]


def _check_json(reply, predicate):
    d = extract_json(reply)
    if d is None:
        return {"ok": False, "detail": "no parsable JSON found"}
    try:
        ok = bool(predicate(d))
    except Exception as e:
        return {"ok": False, "detail": f"predicate error: {e}"}
    return {"ok": ok, "detail": d if not ok else "valid"}


def parse_call(reply: str):
    m = re.search(r"CALL\s+([A-Za-z_][A-Za-z0-9_]*)\s*(\{[^\n]*\})", reply, re.S)
    if not m:
        return None
    try:
        return m.group(1), json.loads(m.group(2))
    except Exception:
        return None


def run_agentic(client: Client, task: dict) -> dict:
    msgs = [{"role": "system", "content": AGENTIC_SYSTEM},
            {"role": "user", "content": task["prompt"]}]
    trace = []
    final = ""
    for turn in range(3):
        r = client.chat(msgs, task["max_tokens"])
        final = r["text"]
        trace.append({"turn": turn + 1, "reply": r["text"], "timing": r})
        call = parse_call(r["text"])
        if call and turn < 2:
            name, arg = call
            if name not in task["tools"]:
                trace[-1]["tool_error"] = f"unknown tool {name}"
                msgs.append({"role": "assistant", "content": r["text"]})
                msgs.append({"role": "user",
                             "content": "RESULT {\"error\": \"unknown tool\"}"})
                continue
            table = task["tools"][name]
            key = next(iter(arg.values()), None)
            value = table.get(str(key))
            trace[-1]["tool"] = name
            trace[-1]["arg"] = arg
            trace[-1]["result"] = value
            msgs.append({"role": "assistant", "content": r["text"]})
            msgs.append({"role": "user", "content": "RESULT " + json.dumps(value)})
        else:
            break
    ok = find_number(final, task["expect"])
    wall = round(sum(t.get("timing", {}).get("wall_s", 0) for t in trace), 2)
    return {"pass": ok, "detail": final[:300], "trace": trace,
            "turns": len(trace), "expect": task["expect"],
            "timing": {"wall_s": wall}}


# ---------------------------------------------------------------------------------------
# driver
# ---------------------------------------------------------------------------------------
def run_single(client: Client, task: dict) -> dict:
    r = client.chat([{"role": "user", "content": task["prompt"]}], task["max_tokens"])
    try:
        chk = task["check"](r["text"])
    except Exception as e:
        chk = {"ok": False, "detail": f"checker error: {e}"}
    return {"pass": bool(chk.get("ok")), "detail": chk.get("detail"),
            "reply": r["text"], "reasoning": r["reasoning"][:2000], "timing": r}


def metrics_snapshot(base_url: str) -> dict:
    """Engine VRAM health, recorded with the run so a paging artifact is visible."""
    try:
        root = base_url.rstrip("/")
        if root.endswith("/v1"):
            root = root[:-3]
        with urllib.request.urlopen(root + "/metrics", timeout=10) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        e = d.get("engine") or {}
        return {k: e.get(k) for k in ("vram_free_mib", "expert_slots", "experts",
                                      "cache_mib", "kv", "spec")}
    except Exception as e:
        return {"error": str(e)[:120]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", default="http://127.0.0.1:9411/v1")
    ap.add_argument("--model", default=None, help="model id (default: ask /v1/models)")
    ap.add_argument("--auto-server", metavar="PROFILE", default=None,
                    help="start the campaign control server for this profile first")
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--only", default=None,
                    help="substring filter on task id or category")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--max-tokens", type=int, default=700, help="override task budgets")
    ap.add_argument("--reasoning-effort", default="off")
    ap.add_argument("--extra-body", default=None, help="JSON merged into every request")
    ap.add_argument("--timeout", type=float, default=900)
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-lock", action="store_true",
                    help="an outer process (run_all) already holds the GPU lock")
    ap.add_argument("--fail-on-miss", action="store_true",
                    help="exit 1 if any task fails (default: exit 0 when every task was graded; "
                         "a model miss is a result, not a harness failure)")
    args = ap.parse_args(argv)
    common.tee("quality-progress.log")

    # --auto-server launches the engine. Hold the campaign GPU lock for the whole run unless
    # an outer process (run_all) already does. ExitStack + atexit makes the release robust to
    # an exception anywhere below without re-indenting the whole body.
    stack = ExitStack()
    if args.auto_server and not args.no_lock:
        stack.enter_context(common.gpu_lock())
    atexit.register(stack.close)

    selected = TASKS + AGENTIC
    if args.only:
        selected = [t for t in selected
                    if args.only.lower() in t["id"].lower()
                    or args.only.lower() in t["category"].lower()]
    if args.list:
        for t in selected:
            print(f"{t['id']:30s} {t['category']:12s} {t['prompt'][:60]!r}")
        print(f"\n{len(selected)} task(s)")
        return 0

    handle = None
    base_url, model = args.base_url, args.model
    if args.auto_server:
        import serve
        handle = serve.start(args.auto_server, ctx=args.ctx)
        base_url, model = handle.url, handle.model
        print(f"auto-server: {base_url} model={model}", flush=True)
    if not model:
        try:
            with urllib.request.urlopen(base_url.rstrip("/") + "/models", timeout=10) as r:
                model = json.loads(r.read().decode("utf-8"))["data"][0]["id"]
        except Exception:
            model = "default"

    extra = json.loads(args.extra_body) if args.extra_body else {}
    client = Client(base_url, model, timeout=args.timeout,
                    reasoning_effort=args.reasoning_effort or None, extra_body=extra)
    stamp = int(time.time())
    out = Path(args.out) if args.out else common.RAW / f"quality-{re.sub(r'[^A-Za-z0-9]+', '-', model)}-{stamp}.json"
    print(f"quality: model={model} tasks={len(selected)} reps={args.reps} -> {out.name}",
          flush=True)
    vram_before = metrics_snapshot(base_url)
    print(f"engine: {vram_before}", flush=True)

    results = []
    vram_after = None
    t0 = time.time()
    try:
        for rep in range(args.reps):
            for i, task in enumerate(selected):
                if task.get("kind") == "single":
                    r = run_single(client, task)
                else:
                    r = run_agentic(client, task)
                r |= {"id": task["id"], "category": task["category"], "rep": rep,
                      "prompt": task["prompt"]}
                results.append(r)
                print(f"  [{i+1:02d}/{len(selected)}] {task['id']:30s} "
                      f"{'PASS' if r['pass'] else 'FAIL'} "
                      f"wall={r['timing']['wall_s']:>6}s "
                      f"{'' if r['pass'] else str(r['detail'])[:80]}", flush=True)
                common.save_json(out, {"model": model, "base_url": base_url,
                                       "started": stamp, "results": results})
        vram_after = metrics_snapshot(base_url)
    finally:
        if handle:
            handle.stop()

    # ---- summary ----
    cats = {}
    for r in results:
        c = cats.setdefault(r["category"], [0, 0])
        c[1] += 1
        c[0] += 1 if r["pass"] else 0
    print("\n=== quality summary ===")
    for c, (ok, n) in sorted(cats.items()):
        print(f"  {c:12s} {ok}/{n}  ({100*ok/n:.0f}%)")
    total_ok = sum(r["pass"] for r in results)
    print(f"  {'TOTAL':12s} {total_ok}/{len(results)}  "
          f"({100*total_ok/max(1,len(results)):.1f}%)  elapsed={time.time()-t0:.0f}s")
    common.save_json(out, {"model": model, "base_url": base_url, "started": stamp,
                           "elapsed_s": round(time.time() - t0, 1),
                           "vram_before": vram_before, "vram_after": vram_after,
                           "summary": {c: {"pass": v[0], "n": v[1]} for c, v in cats.items()},
                           "total": {"pass": total_ok, "n": len(results)},
                           "results": results})
    print(f"\nartifacts: {out}")
    stack.close()
    atexit.unregister(stack.close)
    if args.fail_on_miss and total_ok != len(results):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
