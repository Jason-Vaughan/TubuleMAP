"""Integration test for Issue #13: mesh_pipeline._resolve_data_set_path()
must succeed without a volume_override when run_parameters.json was
written from a headless caller that passed data_set_path as a
pathlib.Path (the exact scenario Phase C1's profiling run hit).

Requires the full pinned environment to import tubulemap.cellpose_tracker.
mesh_pipeline (pulls in segmentation.py -> ultrack/zarr/napari); run on
Monad-1, not on an Apple Silicon dev Mac.
"""
import logging

from tubulemap.cellpose_tracker.mesh_pipeline import _list_run_dirs, _resolve_data_set_path
from tubulemap.cellpose_tracker.parameters import TracingParameters


def test_resolve_data_set_path_succeeds_without_volume_override_when_path_object_used(tmp_path):
    track_dir = tmp_path / "track"
    run_dir = track_dir / "Run_0"
    run_dir.mkdir(parents=True)

    # Stand-in for the actual zarr volume: _resolve_existing_path only
    # checks existence, not zarr structure.
    fake_volume = track_dir / "input.zarr"
    fake_volume.mkdir()

    tp = TracingParameters(data_set_path=fake_volume, kp_path=fake_volume, save_dir=run_dir)
    tp.log = logging.getLogger("test_mesh_pipeline")
    tp.dump_to_json(str(run_dir / "run_parameters.json"))

    run_dirs = _list_run_dirs(track_dir)
    assert run_dirs == [(0, run_dir)]

    resolved_path, params_source = _resolve_data_set_path(
        track_dir=track_dir,
        run_dirs=run_dirs,
        preferred_idx=0,
        volume_override=None,
    )

    assert resolved_path == fake_volume
    assert params_source.get("data_set_path") == str(fake_volume)
