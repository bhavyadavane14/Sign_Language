"""Active dataset preparation entry point for Sign X.

Delegates strictly to the 17-video SignX-AI-Lab pipeline and human-approval gate.
Legacy 5-video scripts have been archived to backend/dataset/legacy_backup/.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

DATASET_DIR = Path(__file__).resolve().parent
BACKEND_DIR = DATASET_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent
SIGNX_LAB_DIR = PROJECT_ROOT / "SignX-AI-Lab"
SCRIPTS_DIR = SIGNX_LAB_DIR / "scripts"
CONFIG_PATH = DATASET_DIR / "active_dataset_config.json"


def load_active_dataset_config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def main() -> int:
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    from prepare_approved_dataset import main as lab_prepare_main

    return lab_prepare_main()


if __name__ == "__main__":
    raise SystemExit(main())
