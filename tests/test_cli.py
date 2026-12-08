import json

import pytest
from PIL import Image

from enhancement_runtime.cli import main
from helpers import low_contrast, scene


@pytest.fixture
def photo(tmp_path):
    path = tmp_path / "photo.png"
    low_contrast(scene()).save(path)
    return path


def test_enhance_writes_the_output(photo, tmp_path, capsys):
    out = tmp_path / "out.jpg"
    code = main([str(photo), "--enhancement", "contrast", "--out", str(out)])
    summary = json.loads(capsys.readouterr().out)
    assert code == 0
    assert summary["changed"] is True and summary["written_to"] == str(out)
    assert "image_base64" not in summary
    with Image.open(out) as img:
        assert img.format == "JPEG" and img.size == (160, 100)


def test_plan_only_writes_nothing(photo, tmp_path, capsys):
    out = tmp_path / "out.png"
    code = main([str(photo), "-e", "contrast", "--plan-only", "--out", str(out)])
    summary = json.loads(capsys.readouterr().out)
    assert code == 0
    assert summary["plan_only"] is True and summary["plan"]["unchanged"] is False
    assert not out.exists()


def test_plan_only_needs_no_out(photo, capsys):
    assert main([str(photo), "-e", "contrast", "--plan-only"]) == 0


def test_an_unchanged_photo_is_still_written(tmp_path, capsys):
    src = tmp_path / "a.png"
    scene().save(src)
    out = tmp_path / "b.png"
    assert main([str(src), "-e", "contrast", "-o", str(out)]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["changed"] is False and out.exists()


def test_params_are_passed_as_json_values(photo, capsys):
    code = main([str(photo), "-e", "straighten", "--plan-only", "-p", "angle_degrees=7.5"])
    summary = json.loads(capsys.readouterr().out)
    assert code == 0 and summary["plan"]["details"]["angle_degrees"] == 7.5


def test_a_bad_parameter_exits_1_and_names_the_field(photo, capsys):
    code = main([str(photo), "-e", "straighten", "--plan-only", "-p", "angle_degrees=99"])
    err = json.loads(capsys.readouterr().err)
    assert code == 1 and err["error"]["field"] == "params.angle_degrees"


def test_an_unknown_enhancement_exits_1(photo, capsys):
    assert main([str(photo), "-e", "nope", "--plan-only"]) == 1
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "unknown_enhancement"


def test_a_missing_file_exits_1(tmp_path, capsys):
    assert main([str(tmp_path / "missing.png"), "-e", "contrast", "--plan-only"]) == 1
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "unreadable_image_path"


def test_a_file_that_is_not_an_image_exits_1(tmp_path, capsys):
    bad = tmp_path / "notes.txt"
    bad.write_text("hello")
    assert main([str(bad), "-e", "contrast", "--plan-only"]) == 1
    assert json.loads(capsys.readouterr().err)["error"]["code"] == "undecodable_image"


def test_list(capsys):
    assert main(["--list"]) == 0
    out = capsys.readouterr().out
    assert "contrast:" in out and "straighten:" in out and "white_balance:" in out


def test_usage_errors_exit_2(photo):
    with pytest.raises(SystemExit) as exc:
        main([str(photo)])
    assert exc.value.code == 2
    with pytest.raises(SystemExit) as exc:
        main([str(photo), "-e", "contrast"])  # no --out and not plan-only
    assert exc.value.code == 2
