"""Build the demo PDFs once if they are missing (they are git-ignored, so a fresh clone does not have them)."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session", autouse=True)
def demo_pdfs():
    needed = [ROOT / "data" / "demo_pdfs" / n for n in ("radioactivity.pdf", "thermodynamics_first_law_reference.pdf")]
    if not all(p.exists() for p in needed):
        subprocess.run([sys.executable, str(ROOT / "scripts" / "make_demo_pdfs.py")], check=True)
