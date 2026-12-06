"""Unit tests for TracingParameters.dump_to_json (Issue #13).

Covers the path-serialization bug: os.PathLike values (data_set_path,
kp_path, save_dir) were silently dropped from run_parameters.json because
json.dumps() cannot serialize pathlib.Path, and the dict comprehension in
dump_to_json() filtered them out with no warning.
"""
import json
import logging

import pytest

from tubulemap.cellpose_tracker.parameters import TracingParameters


def _quiet_params(**kwargs):
    """Build TracingParameters with a real logger attached, as initialization.py
    does in production (trace.log = ...) rather than via the constructor: the
    "log" kwarg is itself an ALL_PARAMETERS key, so passing it through __init__
    gets immediately overwritten by that key's None default.
    """
    tp = TracingParameters(**kwargs)
    tp.log = logging.getLogger("test_parameters")
    return tp


def test_str_and_path_data_set_path_produce_identical_json(tmp_path):
    str_path = str(tmp_path / "input.zarr")
    out_str = tmp_path / "params_str.json"
    out_path_obj = tmp_path / "params_path.json"

    tp_str = _quiet_params(data_set_path=str_path, kp_path=str_path, save_dir=str_path)
    tp_str.dump_to_json(str(out_str))

    tp_path = _quiet_params(
        data_set_path=tmp_path / "input.zarr",
        kp_path=tmp_path / "input.zarr",
        save_dir=tmp_path / "input.zarr",
    )
    tp_path.dump_to_json(str(out_path_obj))

    with open(out_str) as f:
        dumped_str = json.load(f)
    with open(out_path_obj) as f:
        dumped_path = json.load(f)

    for key in ("data_set_path", "kp_path", "save_dir"):
        assert key in dumped_str
        assert key in dumped_path, f"{key} was silently dropped when given as a Path"
        assert isinstance(dumped_path[key], str)
        assert dumped_path[key] == dumped_str[key] == str_path


def test_dump_to_json_warns_and_omits_truly_non_serializable_field(tmp_path, caplog):
    out_file = tmp_path / "params.json"
    tp = _quiet_params(sentinel_unserializable=object())

    with caplog.at_level(logging.WARNING, logger="test_parameters"):
        tp.dump_to_json(str(out_file))

    with open(out_file) as f:
        dumped = json.load(f)

    assert "sentinel_unserializable" not in dumped
    assert any(
        "sentinel_unserializable" in record.message
        for record in caplog.records
    ), "expected an explicit warning naming the omitted field"


def test_dump_to_json_keeps_plain_serializable_values(tmp_path):
    out_file = tmp_path / "params.json"
    tp = _quiet_params(name="demo_run", iterations=7)
    tp.dump_to_json(str(out_file))

    with open(out_file) as f:
        dumped = json.load(f)

    assert dumped["name"] == "demo_run"
    assert dumped["iterations"] == 7
