"""Unit tests for Ultrack solver-backend observability (Issue #15).

Covers trouble_shooting()/trouble_shooting_diameter_only()'s recovery call
counters and the "observed, never inferred" solver backend ('gurobi', 'cbc',
or 'not_invoked') per DEC-006: a run's use_ultrack=True config must never be
read as evidence the solver actually ran.

Requires the full pinned environment (ultrack, mip, zarr, napari/qtpy via
tubulemap/__init__) to import tubulemap.cellpose_tracker.segmentation at
all; run on Monad-1, not on an Apple Silicon dev Mac.
"""
import logging
import sys
import types

from tubulemap.cellpose_tracker import segmentation as seg


class _FakeInterfacingError(Exception):
    pass


def _install_fake_mip(monkeypatch, *, raise_interfacing_error=False, solver_name="GRB"):
    """Install a fake `mip` module so the solver probe is exercised without
    a real Gurobi/CBC install, exactly mirroring ultrack's own
    mip.Model(sense=mip.MAXIMIZE) -> InterfacingError -> CBC fallback."""
    fake_exceptions = types.ModuleType("mip.exceptions")
    fake_exceptions.InterfacingError = _FakeInterfacingError

    fake_mip = types.ModuleType("mip")
    fake_mip.exceptions = fake_exceptions
    fake_mip.MAXIMIZE = "MAXIMIZE"
    fake_mip.GUROBI = "GRB"
    fake_mip.CBC = "CBC"

    class _FakeModel:
        def __init__(self, sense=None):
            if raise_interfacing_error:
                raise fake_exceptions.InterfacingError("no valid Gurobi license")
            self.solver_name = solver_name

    fake_mip.Model = _FakeModel
    monkeypatch.setitem(sys.modules, "mip", fake_mip)
    monkeypatch.setitem(sys.modules, "mip.exceptions", fake_exceptions)
    return fake_mip


def test_probe_solver_backend_falls_back_to_cbc_on_interfacing_error(monkeypatch):
    _install_fake_mip(monkeypatch, raise_interfacing_error=True)
    assert seg._probe_ultrack_solver_backend() == "cbc"


def test_probe_solver_backend_reports_gurobi_when_mip_selects_it(monkeypatch):
    _install_fake_mip(monkeypatch, solver_name="GRB")
    assert seg._probe_ultrack_solver_backend() == "gurobi"


def test_probe_solver_backend_reports_cbc_when_mip_selects_it_directly(monkeypatch):
    _install_fake_mip(monkeypatch, solver_name="CBC")
    assert seg._probe_ultrack_solver_backend() == "cbc"


class _FakeTrace:
    """Minimal stand-in for TracingParameters: only the attributes these helpers touch."""

    def __init__(self, observed_solver_backend=None):
        self.observed_solver_backend = observed_solver_backend or seg.SOLVER_NOT_INVOKED
        self.ultrack_full_calls = 0
        self.ultrack_diameter_calls = 0
        self.log = logging.getLogger("test_segmentation")


def test_log_solver_not_invoked_sets_field_and_logs_explicitly_from_default(caplog):
    trace = _FakeTrace()  # starts at the not_invoked default

    with caplog.at_level(logging.INFO, logger="test_segmentation"):
        seg._log_solver_not_invoked(trace, "no cellpose mask found at center of volume")

    assert trace.observed_solver_backend == seg.SOLVER_NOT_INVOKED == "not_invoked"
    assert any(
        "no cellpose mask found at center of volume" in record.message
        and "not_invoked" in record.message
        for record in caplog.records
    ), "expected an explicit log line naming the reason and the not_invoked state"


def test_log_solver_not_invoked_is_sticky_and_does_not_erase_prior_real_backend(caplog):
    """A later not_invoked recovery call must not overwrite an earlier real
    observation from the same run (TMAP-Rev review item #2 on PR #18)."""
    trace = _FakeTrace(observed_solver_backend="gurobi")

    with caplog.at_level(logging.INFO, logger="test_segmentation"):
        seg._log_solver_not_invoked(trace, "no cellpose mask found at center of volume")

    assert trace.observed_solver_backend == "gurobi"
    assert any(
        "leaving observed_solver_backend=gurobi" in record.message
        for record in caplog.records
    ), "expected an explicit log line explaining the backend was preserved, not reset"


def test_run_ultrack_tracking_records_observed_backend_before_calling_track(monkeypatch, caplog):
    trace = _FakeTrace()
    monkeypatch.setattr(seg, "_probe_ultrack_solver_backend", lambda: "cbc")

    calls = {}

    def fake_track(config, detection, edges, images, overwrite):
        # The backend must already be recorded on trace by the time track() runs,
        # i.e. observed before invocation, not inferred after the fact.
        assert trace.observed_solver_backend == "cbc"
        calls.update(
            config=config, detection=detection, edges=edges, images=images, overwrite=overwrite
        )

    monkeypatch.setattr(seg, "track", fake_track)

    with caplog.at_level(logging.INFO, logger="test_segmentation"):
        seg._run_ultrack_tracking(trace, "CFG", "DET", "EDGES", "NORMALIZED")

    assert trace.observed_solver_backend == "cbc"
    assert calls == {
        "config": "CFG",
        "detection": "DET",
        "edges": "EDGES",
        "images": ["NORMALIZED"],
        "overwrite": True,
    }
    assert any("cbc" in record.message for record in caplog.records)
