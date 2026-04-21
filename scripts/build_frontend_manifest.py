from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from meetsage.services.frontend_manifest import MANIFEST_PATH, write_manifest


def main() -> None:
    path = write_manifest()
    print(f"Manifest written to {path}")


if __name__ == "__main__":
    main()
