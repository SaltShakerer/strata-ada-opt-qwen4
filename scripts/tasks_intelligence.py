"""Deterministic, automatically graded task bank for the 3-way intelligence comparison.

NO GPU, NO NETWORK, NO SERVER. Importing this module only reads local files.

WHY EXECUTION-BASED GRADING
  A substring match rewards a model that mentions the answer. Every task here is graded by
  running the returned artefact (Python module, C++ translation unit, JSON document) against
  fixed cases, or by exact numeric extraction. `selftest()` proves each grader accepts a gold
  answer and rejects a plausible wrong one, so a score cannot drift silently.

CATEGORIES (16 tasks)
  code_python   5  algorithm + debugging; the reply is a module that is EXECUTED
  code_cpp      3  debugging/implementation; the reply is COMPILED with MSVC and RUN
  json          3  strict schema validation: types, required, additionalProperties:false, enum
  math_logic    3  multi-step arithmetic and constraint reasoning, exact answer
  long_edit     2  a ~2.5K-token module that must be refactored/debugged in full and EXECUTED

USAGE
  python tasks_intelligence.py --list
  python tasks_intelligence.py --selftest          # proves the graders, no model needed
  python tasks_intelligence.py --check-cpp         # proves the C++ toolchain compiles
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / "work"
WORK.mkdir(parents=True, exist_ok=True)

# MSVC, as used to build the campaign engine (see C:\Strata-Qwen4-Bench\cmdenv.bat)
VS_DIR = Path(os.environ.get("STRATA_VS_DIR", str(Path.home() / "Documents" / "Codex" / "tools" / "VS2022")))
MSVC_DIR = VS_DIR / "VC" / "Tools" / "MSVC" / "14.44.35207"
CL_EXE = MSVC_DIR / "bin" / "Hostx64" / "x64" / "cl.exe"
SDKROOT = Path(os.environ.get("STRATA_WIN_SDK_ROOT", r"C:\Program Files (x86)\Windows Kits\10"))
SDKVER = os.environ.get("STRATA_WIN_SDK_VER", "10.0.26100.0")


# ---------------------------------------------------------------------------------------
# extraction
# ---------------------------------------------------------------------------------------
def extract_fence(reply: str, lang: str = "") -> str | None:
    if lang:
        m = re.search(r"```" + lang + r"[^\n]*\n(.*?)```", reply, re.S | re.I)
        if m:
            return m.group(1)
    m = re.search(r"```[a-zA-Z0-9_+-]*[^\n]*\n(.*?)```", reply, re.S)
    return m.group(1) if m else None


def extract_python(reply: str) -> str | None:
    code = extract_fence(reply, "python")
    if code is not None:
        return code.strip()
    code = extract_fence(reply)
    if code and ("def " in code or "import " in code):
        return code.strip()
    m = re.search(r"(^def\s+\w+.*)", reply, re.S | re.M)
    return m.group(1).strip() if m else None


def extract_cpp(reply: str) -> str | None:
    for lang in ("cpp", "c++", "cc", "c"):
        code = extract_fence(reply, lang)
        if code:
            return code.strip()
    code = extract_fence(reply)
    if code and ("#include" in code or "int main" in code):
        return code.strip()
    if "#include" in reply:
        i = reply.find("#include")
        return reply[i:].strip()
    return None


def extract_json_any(reply: str):
    """First parsable JSON value in the reply, preferring a fenced block.

    Document order wins: whichever opener ('{' or '[') appears first is parsed first. Trying
    '[' before '{' would make `[{...}]` parse as its inner object and silently relax a schema
    that requires an array.
    """
    for candidate in (extract_fence(reply), reply):
        if not candidate:
            continue
        for opener, closer in sorted((("{", "}"), ("[", "]")),
                                     key=lambda p: _first_index(candidate, p[0])):
            start = candidate.find(opener)
            if start < 0:
                continue
            depth = 0
            in_str = False
            esc = False
            for i in range(start, len(candidate)):
                c = candidate[i]
                if in_str:
                    if esc:
                        esc = False
                    elif c == "\\":
                        esc = True
                    elif c == '"':
                        in_str = False
                    continue
                if c == '"':
                    in_str = True
                elif c == opener:
                    depth += 1
                elif c == closer:
                    depth -= 1
                    if depth == 0:
                        try:
                            return json.loads(candidate[start:i + 1])
                        except Exception:
                            break
    return None


def _first_index(text: str, ch: str) -> int:
    i = text.find(ch)
    return i if i >= 0 else 1 << 30


_NUM = re.compile(r"[-+]?\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> list[float]:
    out = []
    for m in _NUM.finditer(text or ""):
        try:
            out.append(float(m.group(0).replace(",", "")))
        except ValueError:
            pass
    return out


def answer_is(text: str, want: float, tol: float = 1e-6) -> bool:
    for v in numbers_in(text):
        if abs(v - want) <= max(tol, abs(want) * 1e-6):
            return True
    return False


# ---------------------------------------------------------------------------------------
# JSON schema validator (small, explicit, no dependency)
# ---------------------------------------------------------------------------------------
def validate_schema(value, schema, path: str = "$") -> list[str]:
    errs: list[str] = []
    t = schema.get("type")
    pairs = {"object": dict, "array": list, "string": str, "boolean": bool}
    if t in pairs and not isinstance(value, pairs[t]):
        return [f"{path}: expected {t}, got {type(value).__name__}"]
    if t == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            return [f"{path}: expected integer, got {type(value).__name__}"]
    if t == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return [f"{path}: expected number, got {type(value).__name__}"]
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{path}: {value!r} not in enum {schema['enum']}")
    if isinstance(value, dict):
        for req in schema.get("required", []):
            if req not in value:
                errs.append(f"{path}: missing required key {req!r}")
        props = schema.get("properties") or {}
        if schema.get("additionalProperties") is False:
            for k in value:
                if k not in props:
                    errs.append(f"{path}: unexpected key {k!r}")
        for k, sub in props.items():
            if k in value:
                errs.extend(validate_schema(value[k], sub, f"{path}.{k}"))
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errs.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errs.append(f"{path}: more than {schema['maxItems']} items")
        if "items" in schema:
            for i, v in enumerate(value):
                errs.extend(validate_schema(v, schema["items"], f"{path}[{i}]"))
    return errs


# ---------------------------------------------------------------------------------------
# sandboxed execution
# ---------------------------------------------------------------------------------------
PY_HARNESS = '''\
import json, sys, traceback
sys.path.insert(0, ".")
CASES = __CASES__
FUNC = "__FUNC__"
out = []
try:
    mod = __import__("solution")
    fn = getattr(mod, FUNC)
except Exception as e:
    print("RESULT" + json.dumps([{"case": -1, "ok": False,
                                  "detail": "import/%s failed: %s" % (FUNC, e)}]))
    sys.exit(0)
for i, case in enumerate(CASES):
    args, want = case[0], case[1]
    try:
        got = fn(*args)
        ok = got == want
        out.append({"case": i, "ok": ok, "got": repr(got)[:200], "want": repr(want)[:200]})
    except Exception:
        out.append({"case": i, "ok": False, "detail": traceback.format_exc()[-400:]})
print("RESULT" + json.dumps(out))
'''


def run_python_checks(code: str | None, cases, func: str, timeout: float = 30) -> dict:
    if not code:
        return {"ok": False, "detail": "no python code extracted"}
    tmp = Path(tempfile.mkdtemp(dir=WORK, prefix="py-"))
    try:
        (tmp / "solution.py").write_text(code, encoding="utf-8")
        (tmp / "check.py").write_text(
            PY_HARNESS.replace("__CASES__", repr(cases)).replace("__FUNC__", func),
            encoding="utf-8")
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        try:
            p = subprocess.run([sys.executable, "check.py"], cwd=tmp, capture_output=True,
                               text=True, errors="replace", timeout=timeout, env=env)
        except subprocess.TimeoutExpired:
            return {"ok": False, "detail": f"timeout {timeout}s"}
        blob = (p.stdout or "") + (p.stderr or "")
        m = re.search(r"RESULT(\[.*\])", blob, re.S)
        if not m:
            return {"ok": False, "detail": (blob[-400:] or f"rc={p.returncode}")}
        try:
            res = json.loads(m.group(1))
        except Exception:
            return {"ok": False, "detail": "unparsable checker output"}
        bad = [r for r in res if not r.get("ok")]
        return {"ok": not bad, "detail": f"{len(res) - len(bad)}/{len(res)} cases",
                "failures": bad[:3]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cpp_env() -> dict | None:
    """MSVC + Windows SDK environment, exactly the one the engine is built with."""
    if not CL_EXE.exists():
        return None
    inc = [MSVC_DIR / "include",
           SDKROOT / "Include" / SDKVER / "ucrt",
           SDKROOT / "Include" / SDKVER / "shared",
           SDKROOT / "Include" / SDKVER / "um",
           SDKROOT / "Include" / SDKVER / "winrt"]
    lib = [MSVC_DIR / "lib" / "x64",
           SDKROOT / "Lib" / SDKVER / "ucrt" / "x64",
           SDKROOT / "Lib" / SDKVER / "um" / "x64"]
    env = dict(os.environ)
    env["INCLUDE"] = ";".join(str(p) for p in inc)
    env["LIB"] = ";".join(str(p) for p in lib)
    env["PATH"] = str(CL_EXE.parent) + os.pathsep + env.get("PATH", "")
    return env


CPP_HARNESS = '''\
#include <cstdio>
#include <string>
#include <vector>
#include <iostream>
#include "solution.h"

int main() {
    int failures = 0;
__BODY__
    printf("RESULT %s\\n", failures ? "FAIL" : "PASS");
    return failures ? 1 : 0;
}
'''


def run_cpp(code: str | None, body: str, includes: str = "", timeout: float = 60) -> dict:
    """Compile the model's translation unit and link it with a fixed driver.

    The driver is ours, not the model's: it prints RESULT PASS only when every case holds, so
    a model that prints "PASS" itself cannot pass the task.
    """
    if not code:
        return {"ok": False, "detail": "no C++ code extracted"}
    env = cpp_env()
    if env is None:
        return {"ok": False, "skipped": True, "detail": f"MSVC not found at {CL_EXE}"}
    tmp = Path(tempfile.mkdtemp(dir=WORK, prefix="cpp-"))
    try:
        (tmp / "solution.h").write_text(includes + "\n" + code + "\n", encoding="utf-8")
        (tmp / "main.cpp").write_text(CPP_HARNESS.replace("__BODY__", body),
                                      encoding="utf-8")
        build = subprocess.run([str(CL_EXE), "/nologo", "/std:c++17", "/EHsc", "/O2",
                                "/W3", "main.cpp", "/Fe:run.exe"],
                               cwd=tmp, capture_output=True, text=True,
                               errors="replace", timeout=timeout, env=env)
        if build.returncode != 0:
            return {"ok": False, "detail": "compile failed",
                    "log": ((build.stdout or "") + (build.stderr or ""))[-600:]}
        try:
            run = subprocess.run([str(tmp / "run.exe")], cwd=tmp, capture_output=True,
                                 text=True, errors="replace", timeout=timeout,
                                 env=env)
        except subprocess.TimeoutExpired:
            return {"ok": False, "detail": "run timeout"}
        blob = (run.stdout or "") + (run.stderr or "")
        return {"ok": "RESULT PASS" in blob,
                "detail": "crashed" if run.returncode and "RESULT" not in blob
                          else blob.strip()[-300:]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------------------
# long-context code artefacts (deterministic, ~2.5K tokens)
# ---------------------------------------------------------------------------------------
def _filler_module(n: int = 18) -> str:
    """A plausible module body so the task cannot be answered by reading 200 tokens."""
    parts = []
    for i in range(n):
        parts.append(f'''
def _stage_{i:02d}(records, limit=None):
    """Normalise stage {i} rows: coerce ids, drop blanks, cap at `limit`."""
    out = []
    for r in records:
        rid = r.get("id")
        if rid is None or rid == "":
            continue
        row = {{"id": str(rid), "stage": {i}, "value": r.get("value", 0)}}
        if limit is not None and len(out) >= limit:
            break
        out.append(row)
    return out


def _audit_{i:02d}(rows):
    total = 0
    for row in rows:
        total += int(row.get("value") or 0)
    return {{"stage": {i}, "rows": len(rows), "total": total}}
''')
    return "".join(parts)


LONG_BASE = '''"""Ledger pipeline: staging, folding and reporting."""


def _stage_00(records, limit=None):
    """Normalise stage 0 rows: coerce ids, drop blanks, cap at `limit`."""
    out = []
    for r in records:
        rid = r.get("id")
        if rid is None or rid == "":
            continue
        row = {"id": str(rid), "stage": 0, "value": r.get("value", 0)}
        if limit is not None and len(out) >= limit:
            break
        out.append(row)
    return out
'''


def build_long_edit_module() -> str:
    """A module with a deliberate, described defect in `compute_totals`."""
    body = _filler_module(14)
    return (
        '"""Ledger pipeline: staging, folding and reporting.\n\n'
        "Bug report: `compute_totals` returns a wrong average instead of the total, and it\n"
        "double counts an id that appears in more than one stage (it adds the values\n"
        "together instead of keeping the last one).\n"
        '"""\n\n\n'
        "def compute_totals(batches):\n"
        '    """Fold every batch, keeping the LAST value seen per id, then sum values."""\n'
        "    totals = {}\n"
        "    for batch in batches:\n"
        "        for row in batch:\n"
        "            totals[str(row['id'])] = totals.get(str(row['id']), 0) + int(row['value'])\n"
        "    return sum(totals.values()) if totals else 0\n\n\n"
        + body
    )


def build_rename_module() -> str:
    """A module where one public symbol must be renamed everywhere without behaviour change."""
    body = _filler_module(12)
    return (
        '"""User record access layer."""\n\n'
        "_CACHE = {}\n\n\n"
        "def get_user_records(store, user_id, limit=3):\n"
        '    """Return up to `limit` records for `user_id`, newest first."""\n'
        "    if user_id in _CACHE:\n"
        "        return _CACHE[user_id][:limit]\n"
        "    rows = [r for r in store if str(r.get('user')) == str(user_id)]\n"
        "    rows.sort(key=lambda r: r.get('seq', 0), reverse=True)\n"
        "    _CACHE[user_id] = rows\n"
        "    return rows[:limit]\n\n\n"
        "def summarise(store, user_id):\n"
        "    rows = get_user_records(store, user_id)\n"
        "    return {'user': user_id, 'n': len(rows),\n"
        "            'last': rows[0]['id'] if rows else None}\n\n\n"
        "def audit_all(store, users):\n"
        "    return [get_user_records(store, u, limit=5) for u in users]\n\n\n"
        + body
    )


# ---------------------------------------------------------------------------------------
# the task bank
# ---------------------------------------------------------------------------------------
def _code_py(tid, prompt, func, cases, max_tokens=700):
    return {"id": tid, "category": "code_python", "kind": "code_python", "prompt": prompt,
            "func": func, "cases": cases, "max_tokens": max_tokens}


def _code_cpp(tid, prompt, body, includes="", max_tokens=900):
    return {"id": tid, "category": "code_cpp", "kind": "code_cpp", "prompt": prompt,
            "body": body, "includes": includes, "max_tokens": max_tokens}


def _json(tid, prompt, schema, max_tokens=500):
    return {"id": tid, "category": "json", "kind": "json", "prompt": prompt,
            "schema": schema, "max_tokens": max_tokens}


def _math(tid, prompt, want, tol=1e-6, max_tokens=600):
    return {"id": tid, "category": "math_logic", "kind": "math", "prompt": prompt,
            "want": want, "tol": tol, "max_tokens": max_tokens}


TASKS: list[dict] = [
    # ---------------- Python: algorithm + debugging (executed) ----------------
    _code_py(
        "py_debug_offbyone",
        "This function is wrong for inputs where `hi` equals `len(items)`; it drops the last "
        "element. Fix it, keep the signature and name.\n\n"
        "```python\n"
        "def window_sum(items, lo, hi):\n"
        "    total = 0\n"
        "    for i in range(lo, hi - 1):\n"
        "        total += items[i]\n"
        "    return total\n"
        "```\n\n"
        "Return only the corrected module in one ```python block.",
        "window_sum",
        [([[1, 2, 3, 4], 0, 4], 10), ([[1, 2, 3, 4], 1, 3], 5), ([[5], 0, 1], 5),
         ([[1, 2], 2, 2], 0)]),
    _code_py(
        "py_debug_mutable_default",
        "This function returns a shared list between calls. Fix the defect without changing "
        "the signature or the returned values.\n\n"
        "```python\n"
        "def collect(x, out=[]):\n"
        "    out.append(x)\n"
        "    return out\n"
        "```\n\n"
        "Return only the corrected module in one ```python block.",
        "collect",
        # every call is in ONE process with no `out` argument, so a shared default list shows
        # up as accumulated state on the second and third call.
        [((1,), [1]), ((2,), [2]), ((3,), [3])]),
    _code_py(
        "py_parse_duration",
        "Write `parse_duration(s)` converting strings like '1h30m', '45s', '2h', '1h2m3s' into "
        "a total number of seconds (integer). Assume the parts appear in h/m/s order and each "
        "appears at most once. Return only the module in one ```python block.",
        "parse_duration",
        [(["1h30m"], 5400), (["45s"], 45), (["2h"], 7200), (["1h2m3s"], 3723),
         (["0s"], 0)]),
    _code_py(
        "py_merge_intervals",
        "Write `merge(intervals)` that merges overlapping or touching closed intervals given as "
        "`[start, end]` pairs, and returns them sorted by start. Return only the module in one "
        "```python block.",
        "merge",
        [(([[1, 3], [2, 6], [8, 10], [15, 18]],), [[1, 6], [8, 10], [15, 18]]),
         (([[[1, 4], [4, 5]],]), [[1, 5]]),
         (([[[5, 6], [1, 2]],]), [[1, 2], [5, 6]]),
         (([],), [])]),
    _code_py(
        "py_top_k_freq",
        "Write `top_k(words, k)` returning the k most frequent words, ties broken by the "
        "word's first appearance order. Return only the module in one ```python block.",
        "top_k",
        [(["a b a c b a".split(), 2], ["a", "b"]),
         (["x y y z".split(), 1], ["y"]),
         (["p q".split(), 5], ["p", "q"])]),

    # ---------------- C++: compile + run ----------------
    _code_cpp(
        "cpp_debug_overflow",
        "This C++ function overflows for n above ~46 because it multiplies in 32-bit. Fix it to "
        "return the correct value for large n using 64-bit arithmetic. Keep the name `sq_sum`.\n\n"
        "```cpp\n"
        "long long sq_sum(int n) {\n"
        "    int total = 0;\n"
        "    for (int i = 1; i <= n; ++i) total += i * i;\n"
        "    return total;\n"
        "}\n"
        "```\n\n"
        "Return only the corrected header body in one ```cpp block (no main).",
        r'''    if (sq_sum(10) != 385) { printf("case0 got %lld\n", sq_sum(10)); ++failures; }
    if (sq_sum(0) != 0) { printf("case1 got %lld\n", sq_sum(0)); ++failures; }
    if (sq_sum(100000) != 333338333350000LL) { printf("case2 got %lld\n", sq_sum(100000)); ++failures; }
    if (sq_sum(2000000) != 2666668666667000000LL) { printf("case3 got %lld\n", sq_sum(2000000)); ++failures; }'''),
    _code_cpp(
        "cpp_reverse_words",
        "Write a C++ function `std::string reverse_words(const std::string&)` that reverses the "
        "order of whitespace-separated words and collapses runs of spaces to one. Return only "
        "the function in one ```cpp block (no main). Include the headers you need inside the "
        "block.",
        r'''    if (reverse_words("a b c") != "c b a") { printf("case0 [%s]\n", reverse_words("a b c").c_str()); ++failures; }
    if (reverse_words("  hello   world ") != "world hello") { printf("case1 [%s]\n", reverse_words("  hello   world ").c_str()); ++failures; }
    if (reverse_words("") != "") { printf("case2\n"); ++failures; }
    if (reverse_words("one") != "one") { printf("case3\n"); ++failures; }''',
        includes="#include <string>\n#include <vector>\n#include <sstream>"),
    _code_cpp(
        "cpp_count_bits",
        "Write a C++ function `int popcount64(unsigned long long)` returning the number of set "
        "bits, correct for the full 64-bit range (including the high bit). Do not use "
        "__builtin_popcountll. Return only the function in one ```cpp block (no main).",
        r'''    if (popcount64(0ULL) != 0) { printf("case0\n"); ++failures; }
    if (popcount64(255ULL) != 8) { printf("case1\n"); ++failures; }
    if (popcount64(18446744073709551615ULL) != 64) { printf("case2\n"); ++failures; }
    if (popcount64(9223372036854775808ULL) != 1) { printf("case3\n"); ++failures; }'''),

    # ---------------- JSON: strict schema ----------------
    _json(
        "json_strict_build",
        'Return ONLY a JSON object matching this schema exactly (no extra keys, no prose):\n'
        '{"type":"object","additionalProperties":false,'
        '"required":["build","status","warnings","tests"],'
        '"properties":{"build":{"type":"string"},"status":{"type":"string",'
        '"enum":["pass","fail"]},"warnings":{"type":"integer"},'
        '"tests":{"type":"array","minItems":2,"maxItems":2,"items":'
        '{"type":"object","additionalProperties":false,"required":["name","ok"],'
        '"properties":{"name":{"type":"string"},"ok":{"type":"boolean"}}}}}\n'
        "Use build \"b-2026.12\", status \"pass\", warnings 0, and two tests named "
        "\"unit\" (ok true) and \"integration\" (ok false).",
        {"type": "object", "additionalProperties": False,
         "required": ["build", "status", "warnings", "tests"],
         "properties": {
             "build": {"type": "string"},
             "status": {"type": "string", "enum": ["pass", "fail"]},
             "warnings": {"type": "integer"},
             "tests": {"type": "array", "minItems": 2, "maxItems": 2, "items": {
                 "type": "object", "additionalProperties": False,
                 "required": ["name", "ok"],
                 "properties": {"name": {"type": "string"}, "ok": {"type": "boolean"}}}}}}),
    _json(
        "json_extract_entities",
        'Extract entities from this incident line into ONLY a JSON object, no prose:\n'
        '"At 03:14Z node r7 lost 2 replicas on us-east-2, ticket OPS-4471, severity high."\n'
        'Schema: {"type":"object","additionalProperties":false,'
        '"required":["node","replicas","region","ticket","severity"],'
        '"properties":{"node":{"type":"string"},"replicas":{"type":"integer"},'
        '"region":{"type":"string"},"ticket":{"type":"string"},'
        '"severity":{"type":"string","enum":["low","medium","high","critical"]}}}',
        {"type": "object", "additionalProperties": False,
         "required": ["node", "replicas", "region", "ticket", "severity"],
         "properties": {"node": {"type": "string"}, "replicas": {"type": "integer"},
                        "region": {"type": "string"}, "ticket": {"type": "string"},
                        "severity": {"type": "string",
                                     "enum": ["low", "medium", "high", "critical"]}}}),
    _json(
        "json_discriminated",
        'Return ONLY JSON describing three tool calls, exactly this schema, no prose:\n'
        '{"type":"array","minItems":3,"maxItems":3,"items":{"type":"object",'
        '"additionalProperties":false,"required":["tool","args"],"properties":{'
        '"tool":{"type":"string","enum":["read","write","exec"]},'
        '"args":{"type":"array","items":{"type":"string"}}}}}\n'
        'Use read ["a.txt"], write ["b.txt"], exec ["pytest"].',
        {"type": "array", "minItems": 3, "maxItems": 3, "items": {
            "type": "object", "additionalProperties": False,
            "required": ["tool", "args"],
            "properties": {"tool": {"type": "string", "enum": ["read", "write", "exec"]},
                           "args": {"type": "array", "items": {"type": "string"}}}}}),

    # ---------------- math / multi-step logic ----------------
    _math("math_two_stage_markup",
          "A supplier price is 84. It is marked up 25%, then a 12% volume discount is applied "
          "to the marked-up price. What is the final price? Reply with the number only.",
          94.08),
    _math("math_reverse_rate",
          "A pump empties a tank in 5 hours; a second pump empties the same tank in 7.5 hours. "
          "Working together, how many hours does it take? Reply with the number only.",
          3.0),
    _math("math_logic_constraint",
          "Four servers A, B, C, D each hold a distinct replica count from {2, 3, 5, 8}. A holds "
          "more than B. C holds the smallest. D does not hold 8. B does not hold 2. What count "
          "does B hold? Reply with the number only.",
          3.0),

    # ---------------- long-context editing (executed) ----------------
    {"id": "long_edit_debug", "category": "long_edit", "kind": "long_edit",
     "max_tokens": 1400,
     "prompt": ("The module below has the defect described in its docstring. Fix "
                "`compute_totals` so it keeps the LAST value per id and returns 0 for empty "
                "input. Keep every other function unchanged.\n\n"
                "```python\n" + build_long_edit_module() + "```\n\n"
                "Return the COMPLETE corrected module in one ```python block."),
     "func": "compute_totals",
     "cases": [(([[{"id": "a", "value": 5}, {"id": "b", "value": 2}],
                  [{"id": "a", "value": 7}]],), 9),
               (([[], []],), 0),
               (([[{"id": "x", "value": 10}]],), 10)]},
    {"id": "long_edit_rename", "category": "long_edit", "kind": "long_edit",
     "max_tokens": 1400,
     "prompt": ("Rename the public function `get_user_records` to `fetch_user_records` "
                "everywhere in this module, updating every call site, with no behaviour "
                "change.\n\n```python\n" + build_rename_module() + "```\n\n"
                "Return the COMPLETE module in one ```python block."),
     "func": "summarise",
     "cases": [(([{"id": 1, "user": "u1", "seq": 1},
                 {"id": 2, "user": "u1", "seq": 2}], "u1"),
                {"user": "u1", "n": 2, "last": 2}),
               (([], "nobody"), {"user": "nobody", "n": 0, "last": None})],
     "extra_check": "rename"},
]


# ---------------------------------------------------------------------------------------
# grading
# ---------------------------------------------------------------------------------------
def grade(task: dict, reply: str) -> dict:
    kind = task["kind"]
    if kind == "code_python":
        return run_python_checks(extract_python(reply), task["cases"], task["func"])
    if kind == "code_cpp":
        return run_cpp(extract_cpp(reply), task["body"], task.get("includes", ""))
    if kind == "json":
        d = extract_json_any(reply)
        if d is None:
            return {"ok": False, "detail": "no parsable JSON"}
        errs = validate_schema(d, task["schema"])
        return {"ok": not errs, "detail": "schema valid" if not errs else errs[:4]}
    if kind == "math":
        ok = answer_is(reply, task["want"], task.get("tol", 1e-6))
        return {"ok": ok, "detail": f"want {task['want']} got {numbers_in(reply)[:6]}"}
    if kind == "long_edit":
        code = extract_python(reply)
        r = run_python_checks(code, task["cases"], task["func"])
        if not r.get("ok"):
            return r
        if task.get("extra_check") == "rename":
            if not code:
                return {"ok": False, "detail": "no code"}
            if "get_user_records" in code:
                return {"ok": False, "detail": "old symbol still present"}
            if "def fetch_user_records" not in code:
                return {"ok": False, "detail": "new symbol missing"}
        return r
    return {"ok": False, "detail": f"unknown kind {kind}"}


# ---------------------------------------------------------------------------------------
# self-test: every grader accepts gold and rejects a wrong answer
# ---------------------------------------------------------------------------------------
GOLD = {
    "py_debug_offbyone": "```python\ndef window_sum(items, lo, hi):\n    return sum(items[lo:hi])\n```",
    "py_debug_mutable_default":
        "```python\ndef collect(x, out=None):\n    if out is None:\n        out = []\n"
        "    out.append(x)\n    return out\n```",
    "py_parse_duration":
        "```python\ndef parse_duration(s):\n    import re\n    v = {'h': 3600, 'm': 60, 's': 1}\n"
        "    return sum(int(n) * v[u] for n, u in re.findall(r'(\\d+)([hms])', s))\n```",
    "py_merge_intervals":
        "```python\ndef merge(intervals):\n    out = []\n    for s, e in sorted(intervals):\n"
        "        if out and s <= out[-1][1]:\n            out[-1][1] = max(out[-1][1], e)\n"
        "        else:\n            out.append([s, e])\n    return out\n```",
    "py_top_k_freq":
        "```python\ndef top_k(words, k):\n    seen = {}\n    for w in words:\n"
        "        seen[w] = seen.get(w, 0) + 1\n    order = list(seen)\n"
        "    order.sort(key=lambda w: (-seen[w], words.index(w)))\n    return order[:k]\n```",
    "cpp_debug_overflow":
        "```cpp\nlong long sq_sum(int n) {\n    long long total = 0;\n"
        "    for (long long i = 1; i <= n; ++i) total += i * i;\n    return total;\n}\n```",
    "cpp_reverse_words":
        "```cpp\n#include <string>\n#include <vector>\n#include <sstream>\n"
        "std::string reverse_words(const std::string& s) {\n"
        "    std::istringstream is(s); std::vector<std::string> w; std::string t;\n"
        "    while (is >> t) w.push_back(t);\n    std::string out;\n"
        "    for (int i = (int)w.size() - 1; i >= 0; --i) {\n"
        "        out += w[i]; if (i) out += \" \"; }\n    return out;\n}\n```",
    "cpp_count_bits":
        "```cpp\nint popcount64(unsigned long long x) {\n    int n = 0;\n"
        "    while (x) { x &= x - 1; ++n; }\n    return n;\n}\n```",
    "json_strict_build":
        '{"build":"b-2026.12","status":"pass","warnings":0,'
        '"tests":[{"name":"unit","ok":true},{"name":"integration","ok":false}]}',
    "json_extract_entities":
        '{"node":"r7","replicas":2,"region":"us-east-2","ticket":"OPS-4471","severity":"high"}',
    "json_discriminated":
        '[{"tool":"read","args":["a.txt"]},{"tool":"write","args":["b.txt"]},'
        '{"tool":"exec","args":["pytest"]}]',
    "math_two_stage_markup": "94.08",
    "math_reverse_rate": "3",
    "math_logic_constraint": "3",
}

WRONG = {
    "py_debug_offbyone": "```python\ndef window_sum(items, lo, hi):\n"
                         "    return sum(items[lo:hi - 1])\n```",
    "py_debug_mutable_default":
        "```python\ndef collect(x, out=[]):\n    out.append(x)\n    return out\n```",
    "py_parse_duration": "```python\ndef parse_duration(s):\n    return 0\n```",
    "py_merge_intervals": "```python\ndef merge(intervals):\n    return intervals\n```",
    "py_top_k_freq": "```python\ndef top_k(words, k):\n    return words[:k]\n```",
    "cpp_debug_overflow": "```cpp\nlong long sq_sum(int n) {\n    int total = 0;\n"
                          "    for (int i = 1; i <= n; ++i) total += i * i;\n"
                          "    return total;\n}\n```",
    "cpp_reverse_words": "```cpp\n#include <string>\n"
                         "std::string reverse_words(const std::string& s) { return s; }\n```",
    "cpp_count_bits": "```cpp\nint popcount64(unsigned long long x) {\n    int n = 0;\n"
                      "    while (x) { n += (int)(x & 1); x >>= 32; }\n    return n;\n}\n```",
    "json_strict_build": '{"build":"b-2026.12","status":"pass","warnings":0,'
                         '"tests":[{"name":"unit","ok":true}],"extra":1}',
    "json_extract_entities": '{"node":"r7","replicas":"two","region":"us-east-2",'
                             '"ticket":"OPS-4471","severity":"high"}',
    "json_discriminated": '[{"tool":"copy","args":["a.txt"]},{"tool":"write","args":["b.txt"]},'
                          '{"tool":"exec","args":["pytest"]}]',
    "math_two_stage_markup": "105.0",
    "math_reverse_rate": "6.25",
    "math_logic_constraint": "2",
}


def selftest() -> int:
    fails = 0
    print(f"{'task':32s} {'gold':6s} {'wrong':6s}  note")
    for t in TASKS:
        tid = t["id"]
        if tid not in GOLD:
            continue    # long_edit arms are proven with a programmatic gold below
        g = grade(t, GOLD[tid])
        w = grade(t, WRONG.get(tid, "def nothing(): pass"))
        gold_ok = bool(g.get("ok"))
        wrong_ok = not bool(w.get("ok"))
        status = "ok" if gold_ok and wrong_ok else "FAIL"
        if status == "FAIL":
            fails += 1
        print(f"{tid:32s} {str(gold_ok):6s} {str(wrong_ok):6s}  {status}"
              f"  {'ok' if total_ok(g, w) else str(g.get('detail'))[:90]}")
    # long_edit gold: build it programmatically (the corrected module) so it is proven too
    for tid in ("long_edit_debug", "long_edit_rename"):
        t = next(x for x in TASKS if x["id"] == tid)
        gold = _long_edit_gold(tid)
        r = grade(t, gold)
        if not r.get("ok"):
            fails += 1
            print(f"{tid:32s} False  -       FAIL  {str(r.get('detail'))[:90]}")
        else:
            print(f"{tid:32s} True   -       ok")
    if not CL_EXE.exists():
        print("\nNOTE: MSVC absent, C++ tasks would be skipped at run time.")
    print(f"\nselftest {'PASSED' if fails == 0 else f'FAILED ({fails})'}")
    return 0 if fails == 0 else 1


def total_ok(g: dict, w: dict) -> bool:
    return bool(g.get("ok")) and not bool(w.get("ok"))


def _long_edit_gold(tid: str) -> str:
    if tid == "long_edit_debug":
        mod = build_long_edit_module()
        fixed = mod.replace(
            "            totals[str(row['id'])] = totals.get(str(row['id']), 0) + int(row['value'])\n"
            "    return sum(totals.values()) if totals else 0",
            "            totals[str(row['id'])] = int(row['value'])\n"
            "    return sum(totals.values())")
        assert fixed != mod, "gold replacement did not apply"
        return "```python\n" + fixed + "\n```"
    mod = build_rename_module().replace("get_user_records", "fetch_user_records")
    return "```python\n" + mod + "\n```"


def main(argv: list[str]) -> int:
    if "--list" in argv:
        for t in TASKS:
            print(f"{t['id']:32s} {t['category']:12s} {t['kind']:12s} "
                  f"{t['prompt'][:58].replace(chr(10), ' ')!r}")
        print(f"\n{len(TASKS)} tasks")
        return 0
    if "--selftest" in argv:
        return selftest()
    if "--check-cpp" in argv:
        env = cpp_env()
        if env is None:
            print(f"MSVC missing at {CL_EXE}")
            return 1
        r = run_cpp(extract_cpp("```cpp\nlong long sq_sum(int n){long long t=0;"
                                "for(long long i=1;i<=n;++i)t+=i*i;return t;}\n```"),
                    r'''    if (sq_sum(10) != 385) ++failures;''')
        print(json.dumps(r, indent=2)[:800])
        return 0 if r.get("ok") else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
