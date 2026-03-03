"""Compatibility wrapper.

The canonical implementation lives in `tools/report.py`.
"""

from tools.report import main


if __name__ == "__main__":
    raise SystemExit(main())
