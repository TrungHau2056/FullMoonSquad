"""Tài liệu prompt phải khớp code (SPEC R6, đề mục 8 số 8)."""
import re
from pathlib import Path

from app.agents.specs import AGENTS
from app.chat.service import PROMPT, PROMPT_VERSION

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "tech" / "backend" / "prompt-engineering.md"


def test_prompt_doc_matches_prompt_files():
    doc = DOC.read_text(encoding="utf-8").replace("\r\n", "\n")
    prompts = {n: (s.system_prompt, s.prompt_version) for n, s in AGENTS.items()} | {"chat": (PROMPT, PROMPT_VERSION)}
    for name, (prompt, version) in prompts.items():
        m = re.search(rf"<!-- PROMPT:{name} -->\n```text\n(.*?)\n```\n<!-- /PROMPT:{name} -->", doc, re.S)
        assert m, f"thiếu khối prompt {name} trong tài liệu"
        assert m.group(1).strip() == prompt.replace("\r\n", "\n").strip(), f"prompt {name} lệch với code"
        assert version in doc
