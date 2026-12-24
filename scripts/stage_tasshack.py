"""Copy the Tasshack files the server needs into mcpb/tasshack_ref.

Run before packaging, so that the Windows app and the Claude Desktop bundle work
without a clone of Tasshack/dreame-vacuum. The files come from the tagged commit
itself, not from the working tree of the clone, so local edits never ship.
The project is MIT licensed; its LICENSE is copied along.

Usage:  python scripts/stage_tasshack.py [path to the clone]
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

# v2.0.0b22
COMMIT = "74c5188cd57a23974e061f8b17ed71d04d82706c"
SOURCE = "custom_components/dreame_vacuum/dreame"
FILES = [f"{SOURCE}/{name}.py" for name in ("exceptions", "types", "const", "protocol", "resources", "map")]
TARGET = Path(__file__).resolve().parent.parent / "mcpb" / "tasshack_ref"


def main() -> int:
    default = os.environ.get("DREAME_REF_PATH") or "D:/Dev/repos/external/tasshack_dreame_vacuum_ref"
    clone = Path(sys.argv[1] if len(sys.argv) > 1 else default)
    if TARGET.exists():
        shutil.rmtree(TARGET)
    for name in ["LICENSE", *FILES]:
        blob = subprocess.run(["git", "-C", str(clone), "show", f"{COMMIT}:{name}"], capture_output=True, check=True)
        out = TARGET / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(blob.stdout)
    size = sum(p.stat().st_size for p in TARGET.rglob("*") if p.is_file())
    print(f"staged {len(FILES)} files + LICENSE from {COMMIT[:8]} ({size / 1e6:.1f} MB) in {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
