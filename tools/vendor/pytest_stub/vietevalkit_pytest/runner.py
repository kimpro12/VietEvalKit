"""A tiny, offline-friendly `pytest` replacement.

Scope (intentionally minimal):
- Discover `tests/test_*.py` under current working directory.
- Execute top-level callables named `test_*` that take zero parameters.
- Support `-q/--quiet`.

This exists so the repo can run fully offline without external dependencies.
"""

from __future__ import annotations

import argparse
import importlib.util
import inspect
from pathlib import Path
import sys
import traceback
from types import ModuleType
from typing import Callable


def _load_module_from_path(path: Path) -> ModuleType:
    name = f"vek_test_{path.stem}_{abs(hash(str(path)))}"
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import test module: {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _discover_tests(root: Path) -> list[tuple[str, Callable[[], None]]]:
    test_dir = root / "tests"
    tests: list[tuple[str, Callable[[], None]]] = []
    if not test_dir.exists():
        return tests

    for file in sorted(test_dir.glob("test_*.py")):
        mod = _load_module_from_path(file)
        for name, obj in vars(mod).items():
            if not name.startswith("test_") or not callable(obj):
                continue
            try:
                sig = inspect.signature(obj)
            except (TypeError, ValueError):
                continue
            if len(sig.parameters) != 0:
                continue
            tests.append((f"{file.name}::{name}", obj))
    return tests


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("-q", "--quiet", action="store_true")
    args, _unknown = ap.parse_known_args(argv)

    root = Path.cwd().resolve()
    # Ensure repo root is importable for tests that import repo modules.
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    tests = _discover_tests(root)
    if not tests:
        print("No tests found.")
        return 5

    failures: list[tuple[str, str]] = []

    for name, fn in tests:
        try:
            fn()
            if not args.quiet:
                print(f"PASS {name}")
        except BaseException:  # noqa: BLE001
            tb = traceback.format_exc()
            failures.append((name, tb))
            if not args.quiet:
                print(f"FAIL {name}")

    if failures:
        for name, tb in failures:
            print(f"FAIL {name}")
            print(tb)
        print(f"{len(failures)} failed, {len(tests) - len(failures)} passed")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
