"""Sandboxed Python analysis (docs/decisions.md ADR-010).

Executes a code snippet in a separate, resource-limited Python process with an
import allowlist and no inherited environment. The snippet receives `data` and must
assign its output to `result`; `result` is returned as JSON.

# ponytail: subprocess + rlimits + import allowlist is POC-grade isolation. It does
# NOT block network at the kernel level — for production run inside a container/gVisor
# with no network namespace. Ceiling named; upgrade path is containerization.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

ALLOWED_IMPORTS = {"json", "math", "statistics", "collections", "itertools", "re", "datetime"}
try:  # pandas is optional; allow it if installed
    import pandas  # noqa: F401

    ALLOWED_IMPORTS.add("pandas")
except Exception:  # noqa: BLE001
    pass

# Driver runs inside the sandbox process. It restricts imports, sets resource limits,
# loads data, execs the snippet, and prints JSON {ok,result,error}.
_DRIVER = r'''
import builtins, json, sys, resource

CPU_SECONDS = 5
MEM_BYTES = 256 * 1024 * 1024
resource.setrlimit(resource.RLIMIT_CPU, (CPU_SECONDS, CPU_SECONDS))
try:
    resource.setrlimit(resource.RLIMIT_AS, (MEM_BYTES, MEM_BYTES))
except (ValueError, OSError):
    pass

ALLOWED = set(json.loads(sys.argv[3]))
_real_import = builtins.__import__

def _guarded_import(name, *a, **k):
    root = name.split(".")[0]
    if root not in ALLOWED:
        raise ImportError(f"import of '{name}' blocked by sandbox")
    return _real_import(name, *a, **k)

builtins.__import__ = _guarded_import

with open(sys.argv[1]) as f:
    data = json.load(f)
with open(sys.argv[2]) as f:
    code = f.read()

ns = {"data": data, "result": None, "__builtins__": builtins}
try:
    exec(code, ns)
    print(json.dumps({"ok": True, "result": ns.get("result")}, default=str))
except Exception as exc:
    print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}))
'''


async def run_analysis(code: str, data: object, timeout: float = 6.0) -> dict:
    """Run `code` against `data` in the sandbox. Returns {ok, result|error}."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        data_file = tmp_path / "data.json"
        code_file = tmp_path / "code.py"
        driver_file = tmp_path / "driver.py"
        data_file.write_text(json.dumps(data, default=str), encoding="utf-8")
        code_file.write_text(code, encoding="utf-8")
        driver_file.write_text(_DRIVER, encoding="utf-8")

        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-I",  # isolated mode: ignore env/user site
            str(driver_file),
            str(data_file),
            str(code_file),
            json.dumps(sorted(ALLOWED_IMPORTS)),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={"PATH": os.environ.get("PATH", "")},  # minimal env, no secrets
            cwd=tmp,
        )
        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except TimeoutError:
            proc.kill()
            return {"ok": False, "error": f"timeout after {timeout}s"}

        if proc.returncode != 0 and not out:
            return {"ok": False, "error": (err.decode() or "non-zero exit").strip()[:500]}
        try:
            return json.loads(out.decode().strip().splitlines()[-1])
        except (json.JSONDecodeError, IndexError):
            return {"ok": False, "error": f"bad sandbox output: {out.decode()[:300]}"}
