"""The authoring tools: the content checker and the syllabus report."""

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import check_content  # noqa: E402
import hsk  # noqa: E402
import syllabus_report  # noqa: E402


def test_fixture_units_pass_the_checker(capsys):
    assert check_content.main(["--content", "tests/fixtures/content"]) == 0
    out = capsys.readouterr().out
    assert "== unit01: 0 errors" in out and "== unit16: 0 errors" in out


def test_hsk_lists_include_higher_bands():
    assert {1, 2, 3, 4, 5, 6, 7} <= set(hsk.vocab_files())   # 7 = the Band 7–9 list
    assert hsk.load_vocab()["挨着"][0][0] == 6


def test_syllabus_has_no_errors(capsys):
    assert syllabus_report.main(check_only=True) == 0
