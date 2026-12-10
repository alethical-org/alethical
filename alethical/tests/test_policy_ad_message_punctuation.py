"""Policy ad API messages follow the interface sentence-ending rule.

A single standalone sentence has no closing period; a message of 2 or more
sentences keeps every period, including the last one.
"""

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FILES = [
    "alethical/api/services/policy_ads.py",
    "alethical/api/services/policy_ad_files.py",
    "alethical/api/services/profile_owner_content.py",
    "alethical/api/routers/policy_ads.py",
]


def _messages(path: Path) -> list[tuple[int, str]]:
    found = []
    for node in ast.walk(ast.parse(path.read_text())):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", None) or getattr(node.func, "attr", "")
        if "fail" not in name and name != "problem_exception":
            continue
        for arg in [*node.args, *(k.value for k in node.keywords)]:
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                if " " in arg.value:
                    found.append((node.lineno, arg.value))
    return found


@pytest.mark.parametrize("relative", FILES)
def test_messages_end_by_sentence_count(relative: str) -> None:
    path = ROOT / relative
    messages = _messages(path)
    assert messages, f"no messages found in {relative}"
    wrong = []
    for line, text in messages:
        several = bool(re.search(r"[.?!]\s+\S", text))
        if several != text.endswith("."):
            wrong.append(f"{relative}:{line}: {text!r}")
    assert not wrong, "\n".join(wrong)
