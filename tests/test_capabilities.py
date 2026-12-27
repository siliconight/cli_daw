"""The page that says what CLI DAW can do is written from the program, so it is always true."""

import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def test_the_page_is_up_to_date():
    import capabilities
    assert capabilities.PAGE.read_text(encoding="utf-8") == capabilities.page(), "Run: python scripts/capabilities.py"
