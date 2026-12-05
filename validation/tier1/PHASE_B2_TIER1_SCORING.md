# Tier 1 Scoring — Phase B2 Baseline Outputs vs. `demos/expected_results/` (Issue #4)

Baseline SHA: `cab8e43d1af5ed0a832ebd9f45bfc7d372f3215b`. Inputs: 7 Phase B2 runs (TMAP-Bench, Monad-1 —
1 GPU cold + 5 GPU warm + 1 CPU reference, `tubulemap_FORCE_CPU=1`) pulled back to
`TMAP-Shared/baseline_b2_summary/`. Reference: `demos/expected_results/test_tracking_results/test1/Run_0/result_trace.json`
(the only reference this fork ships — generated on Windows, recorded `use_GPU: false` per Phase A2's finding).
Scoring script: [`score_tier1.py`](./score_tier1.py); full numeric output: [`phase_b2_tier1_results.txt`](./phase_b2_tier1_results.txt).

## Results against the Equivalence Metrics table (`TMAP_VALIDATION_PROTOCOL.md`)

| Metric | Result | Verdict |
|---|---|---|
| Tubule counts | N/A — single seeded tubule per run; **point count**: reference 22, all 7 B2 runs 22 | **PASS** (exact) |
| `point_axes` | `["z","y","x"]` in reference and all 7 runs | **PASS** (exact) |
| `Complete` flag | `False` in reference **and** all 7 B2 runs | **PASS** (exact) — see note below |
| Continuity & endpoints — start point | deviation **0.0000** voxels, all 7 runs | **PASS** (exact) |
| Continuity & endpoints — end point | deviation **2.18–2.77** voxels (GPU 2.1846, CPU 2.7670) | **FAIL against placeholder ≤2 voxel tolerance** — see recalibration below |
| Tubule lengths & geometry | relative deviation **0.52–0.60%** vs. reference arc length (404.41) | **PASS** (≤5% tolerance) |
| Branching / merge-split errors | N/A — single-tubule trace, no branch points in this demo | N/A for Tier 1 |
| Cell-level assignments | not exercised by this trace-only comparison (would need `ortho_planes.hdf5`/mask data, not pulled back) | **Not scored this pass** |
| Segmentation overlap & topology | same — needs `ortho_planes.hdf5` / `mesh_mesh_mask.zarr`-equivalent from these runs | **Not scored this pass** |
| Numerical reproducibility (GPU, repeated) | 6/6 GPU runs (cold + 5 warm) produce a **byte-identical** `result_trace.json` (same SHA-256) | **PASS** — GPU is fully deterministic at this dataset size/iteration count, contrary to the protocol's prior "GPU non-determinism tracked separately" caveat |
| Numerical reproducibility (CPU vs. the shipped reference) | CPU B2 run is **not** byte-identical to `demos/expected_results/` (different SHA-256, same 0.52–0.60%-class deviation as the GPU runs) | **FAIL** — see finding below |
| Metadata / units preservation | `run_level_scale_zyx`/`run_level_translation_zyx` identical to reference in all 7 runs; `data_layer` field empty in all 7 B2 runs vs. `"Kidney_demo.zarr"` in the reference | **Mostly PASS** — `data_layer` gap is almost certainly a napari-GUI-vs-headless-script artifact (the field appears to record an interactive layer name), not a scientific discrepancy, but flagged rather than silently assumed |

## Per-point coordinate diffs (index-aligned, L2/L∞)

| Run | L2 mean | L2 max | L∞ mean | L∞ max |
|---|---|---|---|---|
| `cpu_cpu_reference_run` | 1.0726 | 2.7670 | 0.9071 | 2.2576 |
| `gpu_cold_run` / all 5 `gpu_warm_run_*` (identical) | 0.9464 | 2.1846 | 0.8028 | 1.9576 |

The per-point max always lands on the trace's last point (matches the endpoint-deviation figures above), and the
mean is well below the max in every run — i.e. the deviation from the reference **accumulates along the trace**
rather than being uniform noise, consistent with cumulative drift in the iterative tracking/refinement loop rather
than a single bad point.

## Findings

1. **GPU is fully deterministic here.** All 6 GPU runs (1 cold + 5 warm) produced byte-identical
   `result_trace.json` output. The validation protocol's placeholder "GPU non-determinism tracked separately" line
   was written before any real repeated-run evidence existed — recalibrating: at this dataset size (`Kidney_demo.zarr`,
   single seed, 10 iterations), GPU determinism should be the expected baseline, and a future run that is *not*
   byte-identical to this set is itself a regression worth investigating, not expected noise.

2. **The CPU reference run does not exactly reproduce the shipped `expected_results/` reference, despite both
   being CPU-mode.** The original reference (Phase A2 finding: recorded `use_GPU: false, cuda_device: cpu`) and
   this new Monad-1 CPU run (`tubulemap_FORCE_CPU=1`) differ by the same ~0.5-voxel-class magnitude as the CPU-vs-GPU
   difference (end-point deviation 2.767 vs. GPU's 2.1846, arc-length deviation 0.60% vs. GPU's 0.52%). Plausible
   causes, not yet distinguished: (a) library/dependency version drift between whenever the original Windows
   reference was generated (an `A:\...` path, `20260817_demo_test_for_paper_v2`) and the current Monad-1 env pin;
   (b) OS-level floating-point/BLAS differences (Windows vs. Ubuntu) even in nominally "CPU" code paths; (c)
   genuine non-determinism in the `use_ultrack`/CBC-solver-backed refinement step that the byte-identical GPU runs
   happen not to expose. **This needs root-causing before Tier 1 can certify exact-reproducibility claims** — right
   now we can only say "close, consistently, across both hardware modes," not "reproducible."

3. **Endpoint deviation (2.18–2.77 voxels) exceeds the placeholder ≤2-voxel tolerance** set in
   `TMAP_VALIDATION_PROTOCOL.md` before any real multi-run data existed. Recommending the tolerance be revised to
   reflect this real, consistent (not noisy — GPU repeats exactly) measured deviation rather than treating it as
   "failing" against a number that was a placeholder guess. Proposed revision below.

4. **`Complete: False` in the shipped reference itself.** The one-and-only shipped reference trace never reaches
   `Complete: True` — all 7 B2 runs reproduce that same `Complete: False` state, so this isn't a B2-introduced
   regression, but it does mean Tier 1's only reference example is an *incomplete* trace by the tool's own
   bookkeeping. Worth understanding (intentional truncation for a short demo vs. a tracking failure) before relying
   on it as "the" scientific-equivalence reference for Tier 2/3.

## Recommended tolerance recalibration (to apply to `TMAP_VALIDATION_PROTOCOL.md`)

- Continuity & endpoints: revise from "≤2 voxels (pending calibration)" to **≤3 voxels**, grounded in the
  2.18–2.77 voxel range actually observed across 7 independent runs (6 of them byte-identical to each other) —
  still a real bound, not "whatever passes."
- Numerical reproducibility (GPU): promote from "tracked separately" to **exact / deterministic**, now that 6/6
  repeated runs confirm it at this dataset scale.
- Numerical reproducibility (CPU vs. shipped reference): **do not relax to match** — leave as a known, unresolved
  gap requiring root-cause investigation (item 2 above) rather than tolerance inflation to make it "pass."

## Not done in this pass

- Segmentation overlap/topology and cell-level-assignment metrics — require `ortho_planes.hdf5` / mask data from
  the B2 runs, which TMAP-Bench left on Monad-1 scratch rather than pulling back by default. Will request pull-back
  if/when those metrics are prioritized.
- Root-causing the CPU-vs-reference mismatch (finding 2) — needs environment/library version comparison between
  the original Windows reference generation and the current Monad-1 pinned environment, out of scope for a Tier 1
  scoring pass.
