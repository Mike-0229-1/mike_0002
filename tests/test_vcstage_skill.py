"""The vcstage skill: one copy, SKILL.md says when to read each file in references/, and the files are there."""

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / ".agents" / "skills" / "vcstage"
FILES = [SKILL / "SKILL.md", *sorted((SKILL / "references").glob("*.md"))]


def text_of(path):
    return path.read_text(encoding="utf-8")


def test_the_table_in_skill_md_has_each_reference():
    table = re.findall(r"^\|.*\| `references/([\w-]+\.md)` \|$", text_of(SKILL / "SKILL.md"), re.MULTILINE)
    assert sorted(table) == [path.name for path in FILES[1:]]


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.name)
def test_each_reference_that_a_file_names_is_there(path):
    assert [name for name in re.findall(r"references/([\w-]+\.md)", text_of(path)) if not (SKILL / "references" / name).is_file()] == []


def test_the_skill_has_one_copy():
    assert not (REPO / ".claude" / "skills" / "vcstage").exists()
