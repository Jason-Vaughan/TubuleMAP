"""Unit tests for the cellpose_flow_threshold opt-in flag (Issue #10 / EXP-003).

Covers:
- default 0.4 is preserved and serializes into run_parameters.json (zero
  change for anyone not opting in).
- an opt-in 0.0 value is forwarded to cellpose's model.eval() as
  flow_threshold, replacing the previously hardcoded 0.4.
- validation requires a finite real number >= 0: negative, NaN, +inf,
  -inf, bool, and non-numeric values are all rejected with ValueError
  (TMAP-Rev/TMAP-Arc review: `value < 0` alone lets NaN/+inf silently
  through, since both comparisons are False, and raises TypeError
  instead of ValueError for non-numeric input).

parameters.py tests run standalone (no napari/ultrack needed). The
segmentation.py forwarding test needs the full pinned Monad-1 env to
import tubulemap.cellpose_tracker.segmentation at all.
"""
import json
import logging

import pytest

from tubulemap.cellpose_tracker.parameters import TracingParameters


def test_cellpose_flow_threshold_defaults_to_0_4_and_serializes():
    tp = TracingParameters()
    assert tp.cellpose_flow_threshold == 0.4

    tp.log = logging.getLogger("test_cellpose_flow_threshold")
    import tempfile
    import os

    with tempfile.TemporaryDirectory() as td:
        out_file = os.path.join(td, "params.json")
        tp.dump_to_json(out_file)
        with open(out_file) as f:
            dumped = json.load(f)
    assert dumped["cellpose_flow_threshold"] == 0.4


def test_cellpose_flow_threshold_accepts_opt_in_zero():
    tp = TracingParameters(cellpose_flow_threshold=0.0)
    assert tp.cellpose_flow_threshold == 0.0


def test_cellpose_flow_threshold_rejects_negative_value():
    with pytest.raises(ValueError):
        TracingParameters(cellpose_flow_threshold=-0.1)


def test_cellpose_flow_threshold_accepts_zero():
    tp = TracingParameters(cellpose_flow_threshold=0.0)
    assert tp.cellpose_flow_threshold == 0.0


def test_cellpose_flow_threshold_accepts_default_0_4():
    tp = TracingParameters(cellpose_flow_threshold=0.4)
    assert tp.cellpose_flow_threshold == 0.4


@pytest.mark.parametrize(
    "bad_value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        False,
        "0.4",
        None,
        -1,
    ],
    ids=["nan", "+inf", "-inf", "bool_true", "bool_false", "string", "none", "negative_int"],
)
def test_cellpose_flow_threshold_rejects_nonfinite_bool_and_nonnumeric_values(bad_value):
    """`value < 0` alone is not sufficient: NaN < 0 and +inf < 0 are both
    False in Python, so both would silently pass unvalidated, and comparing
    a non-numeric value (str/None) against 0 raises TypeError, not the
    promised ValueError."""
    with pytest.raises(ValueError):
        TracingParameters(cellpose_flow_threshold=bad_value)


def test_run_cellpose_forwards_opt_in_flow_threshold_to_model_eval():
    """run_cellpose() must pass trace.cellpose_flow_threshold through to
    model.eval(), not the old hardcoded 0.4 -- this is the whole point of
    Issue #10's opt-in flag."""
    import numpy as np

    from tubulemap.cellpose_tracker import segmentation as seg

    class _FakeModel:
        def eval(self, raw, diameter, flow_threshold, cellprob_threshold, channels):
            _FakeModel.last_flow_threshold = flow_threshold
            return np.zeros((2, 2), dtype="uint16"), None, None

    class _FakeTrace:
        def __init__(self, cellpose_flow_threshold):
            self.model = _FakeModel()
            self.current_raw = np.zeros((2, 2), dtype="uint16")
            self.current_valid_mask = None
            self.diameter = 81
            self.cellpose_flow_threshold = cellpose_flow_threshold

    trace_default = _FakeTrace(cellpose_flow_threshold=0.4)
    seg.run_cellpose(trace_default)
    assert _FakeModel.last_flow_threshold == 0.4

    trace_opt_in = _FakeTrace(cellpose_flow_threshold=0.0)
    seg.run_cellpose(trace_opt_in)
    assert _FakeModel.last_flow_threshold == 0.0
