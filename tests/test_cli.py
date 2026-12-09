"""The command line: `parseiropdf <in.pdf> [-o out] [--to md|json] [--mode ...] [--pages ...]`."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from parseiropdf import __version__, convert
from parseiropdf.cli import main
from tests.test_api import _red_cell, bare, report, tagged, two_pages


def test_markdown_goes_to_standard_output_by_default(tmp_path, capsys):
    path = tagged(tmp_path)
    assert main([str(path)]) == 0
    out = capsys.readouterr().out
    assert out == convert(path)
    assert "|Name|Qty|" in out.splitlines()


def test_json_goes_to_a_file_and_an_output_name_ending_in_json_chooses_it(tmp_path, capsys):
    path, out = tagged(tmp_path), tmp_path / "out.json"
    assert main([str(path), "-o", str(out)]) == 0
    assert capsys.readouterr().out == ""
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["version"] == 1 and data["mode"] == "document"
    assert out.read_text(encoding="utf-8") == convert(path, to="json")


def test_to_overrides_the_name_of_the_output(tmp_path):
    path, out = tagged(tmp_path), tmp_path / "out.json"
    assert main([str(path), "-o", str(out), "--to", "md"]) == 0
    assert out.read_text(encoding="utf-8") == convert(path)


def test_mode_and_pages(tmp_path, capsys):
    path = report(tmp_path, pages=3)
    assert main([str(path), "--mode", "tables", "--pages", "2-3"]) == 0
    out = capsys.readouterr().out
    assert "<!-- page 1 -->" not in out and "<!-- page 2 -->" in out and "<!-- page 3 -->" in out
    assert main([str(two_pages(tmp_path)), "--pages", "1", "--to", "json"]) == 0
    assert [p["number"] for p in json.loads(capsys.readouterr().out)["pages"]] == [1]


def test_the_places_the_body_starts_and_ends_can_be_given(tmp_path, capsys):
    path = bare(tmp_path, top=22)
    assert main([str(path), "--mode", "tables"]) == 0
    assert "|Rank|Name|Score|" not in capsys.readouterr().out.splitlines()
    assert main([str(path), "--mode", "tables", "--header-mm", "10", "--footer-mm", "15"]) == 0
    assert "|Rank|Name|Score|" in capsys.readouterr().out.splitlines()


def test_shading_keeps_the_text_of_a_cell_filled_red(tmp_path, capsys):
    path = _red_cell(tmp_path)
    assert main([str(path)]) == 0
    assert "Widget" not in capsys.readouterr().out
    assert main([str(path), "--shading"]) == 0
    assert "|Slot|Widget|" in capsys.readouterr().out.splitlines()


def test_a_file_that_cannot_be_read_is_an_error_with_its_reason(tmp_path, capsys):
    assert main([str(report(tmp_path)), "--mode", "document"]) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.startswith("parseiropdf: ") and "tagged tables" in captured.err
    assert main([str(tmp_path / "missing.pdf")]) == 1
    assert "no such file" in capsys.readouterr().err


@pytest.mark.parametrize("args", [["--mode", "everything"], ["--to", "html"], ["--pages", "0"], ["--pages", "a-b"], []])
def test_bad_usage_exits_with_status_2(tmp_path, args, capsys):
    argv = ([str(tagged(tmp_path))] if args else []) + args
    with pytest.raises(SystemExit) as stop:
        main(argv)
    assert stop.value.code == 2
    assert capsys.readouterr().err


def test_the_version(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0 and capsys.readouterr().out.strip() == f"parseiropdf {__version__}"


def test_the_package_runs_as_a_module(tmp_path):
    src = Path(__file__).resolve().parent.parent / "src"
    done = subprocess.run([sys.executable, "-m", "parseiropdf", str(tagged(tmp_path))], capture_output=True, text=True,
                          encoding="utf-8", env={**os.environ, "PYTHONPATH": str(src)}, cwd=tmp_path)
    assert done.returncode == 0 and "|Bolt|4|" in done.stdout.splitlines()
