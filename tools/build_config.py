"""Portable, explicit binary/toolchain inputs for the ROM builders."""
import os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
INPUTS = Path(os.environ.get("N3_INPUTS", ROOT / "inputs")).resolve()
SDK = INPUTS / "sdk"
KEYS = INPUTS / "keys"
R8 = SDK / "r8.jar"
