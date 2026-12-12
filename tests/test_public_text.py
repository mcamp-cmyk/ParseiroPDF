"""The repository is public: its text names no private project, event or document it was built beside. The
patterns are written so that this file does not match them itself."""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = re.compile(r"\bS[YOP]LG\d\d|\bLA\s?2\d\b|\b[Oo]lymp|\bParalymp|\bodf[_]valid|\bCCDE[F]|\bORI[S]\b")


def _tracked() -> list[Path]:
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    return [ROOT / name for name in out.splitlines() if name.endswith((".py", ".md", ".toml", ".txt", ".yaml"))]


def test_no_tracked_text_names_the_projects_it_was_built_beside():
    hits = [f"{path.relative_to(ROOT)}:{n}: {line.strip()[:80]}"
            for path in _tracked() if path.is_file()
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
            if FORBIDDEN.search(line)]
    assert hits == []
