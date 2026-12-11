"""Daily MEGA backup entry point (GitHub Actions: .github/workflows/mega-backup.yml)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from teacher_app.maintenance.mega_backup import run_backup


def main() -> int:
    result = run_backup()
    print(f"teacher-mega-backup ok={result['ok']} db={result['dbFile']} copied={result['copied']}/{result['total']} error={result['error']}", flush=True)
    return 0 if result["dbFile"] else 1


if __name__ == "__main__":
    sys.exit(main())
