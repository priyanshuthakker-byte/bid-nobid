#!/usr/bin/env python3
"""
Preflight — runs before uvicorn on Render and in GitHub Actions.
Stops the deploy if any module fails to import, an internal import name is missing,
a name is undefined, or a merge marker is left in a file.
"""
import ast
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

SKIP = {"preflight_check.py", "smoke_test.py", "nascent_scanner.py"}
CONFLICT_MARKERS = ("<<<<<<< ", ">>>>>>> ")


def py_files():
    for p in sorted(ROOT.rglob("*.py")):
        if p.name in SKIP or "tests" in p.parts or ".git" in p.parts:
            continue
        yield p


def main() -> None:
    errors = []
    local = {p.stem for p in py_files()} | {"core"}
    for p in py_files():
        src = p.read_text(encoding="utf-8")
        for m in CONFLICT_MARKERS:
            if m in src:
                errors.append(f"{p.name}: merge marker '{m.strip()}'")
        try:
            tree = ast.parse(src, str(p))
        except SyntaxError as e:
            errors.append(f"{p.name}: syntax error {e}")
            continue
        # every `from <local module> import name` must resolve
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom) and n.module and n.module.split(".")[0] in local:
                try:
                    mod = importlib.import_module(n.module)
                except Exception as e:
                    errors.append(f"{p.name}:{n.lineno} cannot import {n.module}: {e}")
                    continue
                for a in n.names:
                    if a.name != "*" and not hasattr(mod, a.name):
                        errors.append(f"{p.name}:{n.lineno} '{a.name}' missing in {n.module}")
    # undefined names (pyflakes optional)
    try:
        from pyflakes import api as _pf, reporter as _rep
        import io
        out = io.StringIO()
        for p in py_files():
            _pf.check(p.read_text(encoding="utf-8"), str(p.relative_to(ROOT)), _rep.Reporter(out, out))
        for line in out.getvalue().splitlines():
            if "undefined name" in line:
                errors.append(line)
    except ImportError:
        pass
    try:
        importlib.import_module("main")
    except Exception as e:
        errors.append(f"main.py import failed: {e}")

    if errors:
        print("Preflight FAILED:")
        for e in errors:
            print("  -", e)
        raise SystemExit(1)
    print("Preflight passed: all modules import, no missing names.")


if __name__ == "__main__":
    main()
