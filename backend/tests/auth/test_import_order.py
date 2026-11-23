"""auth 與 penalties 互相呼叫（ADR-08）：不論哪個先被 import 都不會循環匯入出錯。

每個順序用一個全新的 Python 程序測試，避免被這個測試程序已經載入的模組影響。
"""
import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "first, second",
    [("app.penalties.service", "app.auth.service"), ("app.auth.service", "app.penalties.service")],
)
def test_import_order_does_not_matter(first, second):
    code = (
        f"import {first}, {second}\n"
        "import app.auth.service as a, app.penalties.service as p\n"
        "assert callable(a.get_credit_score) and callable(p.ensure_can_book)\n"
        "import app.main\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND_DIR, env=os.environ.copy(),
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr


def test_auth_service_imports_penalties_only_inside_functions():
    """ADR-08：auth/service.py 的模組最上層不 import penalties。"""
    tree = ast.parse((BACKEND_DIR / "app" / "auth" / "service.py").read_text(encoding="utf-8"))
    top_level = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module:
            top_level.append(node.module)
            top_level.extend(f"{node.module}.{a.name}" for a in node.names)
        elif isinstance(node, ast.Import):
            top_level.extend(a.name for a in node.names)
    assert not [m for m in top_level if m.startswith("app.penalties")], top_level
