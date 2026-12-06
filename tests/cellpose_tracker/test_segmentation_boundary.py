"""Boundary-level tests for Issue #15 (TMAP-Rev review items 1-3).

Exercises the REAL trouble_shooting() / trouble_shooting_diameter_only()
control flow (not just the small helpers), with every heavy dependency
(ultrack/zarr/cellpose call sites) monkeypatched so the test is fast and
deterministic while still driving the actual function bodies. Covers:

- not_invoked path (no candidate mask at the center of the volume) for
  both stages, asserting the relevant call counter and geometry
  (found_mask/df_current/centroid_ijk) are reset exactly as before.
- CBC-fallback path (track() is reached) for both stages, asserting
  observed_solver_backend == 'cbc', the call counter, and that the
  resulting mask/centroid/df_current match what the mocked pipeline
  produced (i.e. the new instrumentation changed nothing about geometry).
- A sentinel exception raised inside track() propagates out of both
  functions uncaught (review item #1) -- previously swallowed by
  trouble_shooting_diameter_only's bare except.

Requires the full pinned Monad-1 env to import segmentation.py at all.
"""
import logging
import types

import numpy as np
import pandas as pd
import pytest

from tubulemap.cellpose_tracker import segmentation as seg


class _FakeConfig:
    def __init__(self):
        self.segmentation_config = types.SimpleNamespace()
        self.linking_config = types.SimpleNamespace()
        self.tracking_config = types.SimpleNamespace()
        self.data_config = types.SimpleNamespace()


def _make_fake_trace(tmp_path, model_suite_dir):
    trace = types.SimpleNamespace()
    trace.log = logging.getLogger("test_segmentation_boundary")
    trace.current_chunk = "fake-chunk"
    trace.dim = 10
    trace.diameter = 50
    trace.jitter = 5
    trace.model_name = "fake_model"
    trace.model_suite = str(model_suite_dir)
    trace.next_run_folder = str(tmp_path)
    trace.use_GPU = False
    trace.cuda_device = "cpu"
    trace.ultrack_full_calls = 0
    trace.ultrack_diameter_calls = 0
    trace.observed_solver_backend = seg.SOLVER_NOT_INVOKED
    trace.df_current = None
    trace.centroid_ijk = None
    trace.current_mask = None
    trace.found_mask = False
    trace.ts_correlations = None
    return trace


def _patch_pipeline(monkeypatch, *, has_mask, raise_in_track=None, solver="cbc"):
    """Patch every heavy call site trouble_shooting*/trouble_shooting_diameter_only
    touch, with content controlled by `has_mask` (whether a candidate mask
    exists at the volume center) and `raise_in_track` (an exception type to
    raise from track(), or None for normal completion)."""
    n_frames = 3
    dim = 10
    center = dim // 2

    monkeypatch.setattr(seg, "set_slice_view_ut", lambda trace, points=None: (None, None, None))
    monkeypatch.setattr(
        seg, "get_volume",
        lambda P, direction_cosines, image, size=None, spacing=None: (
            None, np.zeros((n_frames, dim, dim), dtype=np.uint16)
        ),
    )

    def fake_create_zarr(shape, dtype, path, chunks=None, overwrite=True):
        arr = np.zeros(shape, dtype=dtype)
        if "cellpose_labels" in str(path) and has_mask:
            arr[:, center, center] = 1
        return arr

    monkeypatch.setattr(seg, "create_zarr", fake_create_zarr)
    monkeypatch.setattr(seg, "array_apply", lambda *a, **k: None)
    monkeypatch.setattr(seg, "Cellpose", lambda **k: (lambda *a, **k2: None))
    monkeypatch.setattr(seg, "normalize", lambda *a, **k: None)
    monkeypatch.setattr(seg, "remove_background", lambda *a, **k: None)
    monkeypatch.setattr(
        seg, "_labels_to_contours_safe",
        lambda labels, sigma, trace: (np.zeros((1, dim, dim)), np.zeros((1, dim, dim))),
    )
    monkeypatch.setattr(seg, "MainConfig", _FakeConfig)
    monkeypatch.setattr(seg, "_probe_ultrack_solver_backend", lambda: solver)

    def fake_track(config, detection, edges, images, overwrite):
        if raise_in_track is not None:
            raise raise_in_track("sentinel track() failure")

    monkeypatch.setattr(seg, "track", fake_track)

    center_label = 7
    tracks_df = pd.DataFrame({"t": [0], "track_id": [center_label], "y": [center], "x": [center]})
    monkeypatch.setattr(seg, "to_tracks_layer", lambda config: (tracks_df, None))

    tracking_labels = np.zeros((1, dim, dim), dtype=np.uint16)
    tracking_labels[0, center, center] = center_label
    monkeypatch.setattr(seg, "tracks_to_zarr", lambda config, df: tracking_labels)

    monkeypatch.setattr(
        seg, "compute_mask_correlation",
        lambda cellpose_labels_list, labels_t0, center_coords: [
            {"model": "fake_model", "diameter": 50, "iou": 0.9}
        ],
    )
    monkeypatch.setattr(seg, "delete_zarr_temp_files", lambda trace: None)


@pytest.mark.parametrize("func_name", ["trouble_shooting_diameter_only", "trouble_shooting"])
def test_not_invoked_path_resets_geometry_and_counts_call(monkeypatch, tmp_path, func_name):
    model_suite_dir = tmp_path / "models"
    model_suite_dir.mkdir()
    (model_suite_dir / "fake_model").write_text("x")

    trace = _make_fake_trace(tmp_path, model_suite_dir)
    _patch_pipeline(monkeypatch, has_mask=False)

    getattr(seg, func_name)(trace)

    assert trace.observed_solver_backend == seg.SOLVER_NOT_INVOKED
    assert trace.found_mask is False
    assert trace.df_current is None
    assert trace.centroid_ijk is None
    if func_name == "trouble_shooting_diameter_only":
        assert trace.ultrack_diameter_calls == 1
        assert trace.ultrack_full_calls == 0
    else:
        assert trace.ultrack_full_calls == 1
        assert trace.ultrack_diameter_calls == 0


@pytest.mark.parametrize("func_name", ["trouble_shooting_diameter_only", "trouble_shooting"])
def test_cbc_fallback_path_records_backend_and_preserves_mocked_geometry(monkeypatch, tmp_path, func_name):
    model_suite_dir = tmp_path / "models"
    model_suite_dir.mkdir()
    (model_suite_dir / "fake_model").write_text("x")

    trace = _make_fake_trace(tmp_path, model_suite_dir)
    _patch_pipeline(monkeypatch, has_mask=True, solver="cbc")

    getattr(seg, func_name)(trace)

    assert trace.observed_solver_backend == "cbc"
    assert trace.found_mask is True
    assert trace.centroid_ijk is not None
    assert list(trace.centroid_ijk) == [5, 5]  # center pixel coords baked into the mocked tracks_df
    assert trace.df_current["label"].iloc[0] == 7  # center_label baked into the mocked pipeline
    if func_name == "trouble_shooting_diameter_only":
        assert trace.ultrack_diameter_calls == 1
    else:
        assert trace.ultrack_full_calls == 1


def test_not_invoked_after_prior_cbc_observation_stays_sticky(monkeypatch, tmp_path):
    """Review item #2: a later not_invoked recovery call must not erase an
    earlier real observation from the same run."""
    model_suite_dir = tmp_path / "models"
    model_suite_dir.mkdir()
    (model_suite_dir / "fake_model").write_text("x")

    trace = _make_fake_trace(tmp_path, model_suite_dir)

    _patch_pipeline(monkeypatch, has_mask=True, solver="cbc")
    seg.trouble_shooting_diameter_only(trace)
    assert trace.observed_solver_backend == "cbc"

    _patch_pipeline(monkeypatch, has_mask=False)
    seg.trouble_shooting_diameter_only(trace)

    assert trace.observed_solver_backend == "cbc", (
        "a later not_invoked recovery call erased the earlier real cbc observation"
    )
    assert trace.found_mask is False  # this call's own outcome is still applied correctly


@pytest.mark.parametrize("func_name", ["trouble_shooting_diameter_only", "trouble_shooting"])
def test_track_exception_propagates_uncaught(monkeypatch, tmp_path, func_name):
    """Review item #1: a real exception from track() must not be silently
    swallowed and reported as a generic 'random error' -- it must propagate."""

    class _SentinelError(RuntimeError):
        pass

    model_suite_dir = tmp_path / "models"
    model_suite_dir.mkdir()
    (model_suite_dir / "fake_model").write_text("x")

    trace = _make_fake_trace(tmp_path, model_suite_dir)
    _patch_pipeline(monkeypatch, has_mask=True, raise_in_track=_SentinelError)

    with pytest.raises(_SentinelError):
        getattr(seg, func_name)(trace)
