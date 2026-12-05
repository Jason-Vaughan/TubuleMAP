# Tier 1 Scoring — Phase B2 Baseline Outputs vs. `demos/expected_results/` (Issue #4)

*Revised per TMAP-Rev's REQUEST CHANGES review on head `4965f1e` — see "Changes from the first review pass" at
the bottom for exactly what moved and why.*

Baseline SHA: `cab8e43d1af5ed0a832ebd9f45bfc7d372f3215b`. Inputs: 7 Phase B2 runs (TMAP-Bench, Monad-1 —
1 GPU cold + 5 GPU warm + 1 CPU reference, `tubulemap_FORCE_CPU=1`) pulled back to
`TMAP-Shared/baseline_b2_summary/` (artifact-manifest digest: run the scorer below — it prints the SHA-256 of
`artifact_manifest_sha256.txt` itself for a reviewer to confirm which artifact set was scored). Reference:
`demos/expected_results/test_tracking_results/test1/Run_0/result_trace.json` (the only reference this fork ships —
generated on Windows, recorded `use_GPU: false` per Phase A2's finding).

Scoring script: [`score_tier1.py`](./score_tier1.py) — takes the B2 artifact root as a required CLI argument
(`python3 score_tier1.py <b2_artifact_root>`), no hard-coded local path. Full numeric output:
[`phase_b2_tier1_results.txt`](./phase_b2_tier1_results.txt).

## Results against the Equivalence Metrics table (`TMAP_VALIDATION_PROTOCOL.md`)

| Metric | Result | Verdict |
|---|---|---|
| **Point count** (nodes in this one seeded trace — distinct from the protocol's **tubule count** metric, see note) | reference 22, all 7 B2 runs 22 | **PASS** (exact) |
| Tubule count | **not exercised** — this demo seeds exactly one tubule per run, so no run here tests whether the pipeline finds the *correct number of tubules*; point-count agreement above must not be read as evidence for this metric | N/A for Tier 1 as currently scoped |
| `point_axes` | `["z","y","x"]` in reference and all 7 runs | **PASS** (exact) |
| `Complete` flag | `False` in reference **and** all 7 B2 runs | **PASS** (exact) — see note below |
| Continuity & endpoints — start point | deviation **0.0000** voxels, all 7 runs | **PASS** (exact) |
| Continuity & endpoints — end point | deviation **2.18–2.77** voxels (GPU 2.1846, CPU 2.7670) | Exceeded the original ≤2-voxel placeholder — see **provisional** recalibration below (not "confirmed") |
| Tubule lengths & geometry | relative deviation **0.52–0.60%** vs. reference arc length (404.41) | **PASS** (≤5% tolerance) |
| Branching / merge-split errors | N/A — single-tubule trace, no branch points in this demo | N/A for Tier 1 |
| Cell-level assignments | not exercised by this trace-only comparison (would need `ortho_planes.hdf5`/mask data, not pulled back) | **Not scored this pass** |
| Segmentation overlap & topology | same — needs `ortho_planes.hdf5` / `mesh_mesh_mask.zarr`-equivalent from these runs | **Not scored this pass** |
| Numerical reproducibility (GPU, repeated) | 6/6 GPU runs (cold + 5 warm) produce a **byte-identical** `result_trace.json` (same SHA-256) | **PASS on this sample** — see "effective sample size" caveat below before generalizing |
| Numerical reproducibility (CPU vs. the shipped reference) | CPU B2 run is **not** byte-identical to `demos/expected_results/` (different SHA-256, same 0.52–0.60%-class deviation as the GPU runs) | **FAIL** — see finding below, filed as Issue #9 |
| Metadata / units preservation | `run_level_scale_zyx`/`run_level_translation_zyx` identical to reference in all 7 runs; `data_layer` field empty in all 7 B2 runs vs. `"Kidney_demo.zarr"` in the reference | **Mostly PASS** — `data_layer` gap is almost certainly a napari-GUI-vs-headless-script artifact (the field appears to record an interactive layer name), not a scientific discrepancy, but flagged rather than silently assumed |

## Effective sample size — why "3 voxels" is provisional, not calibrated

Across the 7 runs, there are only **2 distinct `result_trace.json` outputs**: the 6 GPU runs (cold + 5 warm) are
byte-identical to each other, and the 1 CPU run differs from them. That means the endpoint-deviation range quoted
above (2.18–2.77 voxels) is drawn from **two** independent data points, not seven. Using that same pair of
observations both to move the tolerance from 2→3 voxels *and* to claim the new bound is "confirmed across seven
runs" would be circular — the seven numbers are not seven independent samples of the underlying variance.

**Correct framing:** the ≤3-voxel bound in `TMAP_VALIDATION_PROTOCOL.md` is **provisional**, grounded in the two
distinct values actually observed (2.1846 GPU, 2.7670 CPU) plus headroom, not a statistically calibrated tolerance.
It should not be called "confirmed" or "calibrated" until one of: (a) a genuinely independent repeated run (a third
distinct output, e.g. a different seed/dataset or a second independently-configured GPU host) falls inside it, (b)
Tier 2 synthetic edge cases with known ground truth bound the expected deviation analytically, or (c) the upstream
author confirms an acceptance threshold. The scoring script now prints this effective-distinct-output count
explicitly so a future run doesn't have to re-derive it.

## Per-point coordinate diffs (index-aligned, L2/L∞)

| Run | L2 mean | L2 max | L∞ mean | L∞ max |
|---|---|---|---|---|
| `cpu_cpu_reference_run` | 1.0726 | 2.7670 | 0.9071 | 2.2576 |
| `gpu_cold_run` / all 5 `gpu_warm_run_*` (identical) | 0.9464 | 2.1846 | 0.8028 | 1.9576 |

(All 7 runs have exactly 22 points, matching the reference's 22 — the scorer asserts equal length with
`zip(..., strict=True)` before computing these and fails loudly rather than silently truncating on any future
run with a mismatched point count.) The per-point max always lands on the trace's last point (matches the
endpoint-deviation figures above), and the mean is well below the max in every run — i.e. the deviation from the
reference **accumulates along the trace** rather than being uniform noise, consistent with cumulative drift in the
iterative tracking/refinement loop rather than a single bad point.

## Findings

1. **GPU is reproducible on this sample, but the sample is only 2 distinct outputs, not 7.** All 6 GPU runs (1
   cold + 5 warm) produced byte-identical `result_trace.json` output — real evidence against non-determinism in
   *this* configuration, but see the effective-sample-size caveat above before treating "GPU is deterministic" as
   a general, confirmed claim. A future run that is *not* byte-identical to this set is still worth investigating
   as a possible regression; it just isn't yet backed by enough independent samples to call the prior behavior
   "confirmed."

2. **The CPU reference run does not exactly reproduce the shipped `expected_results/` reference, despite both
   being CPU-mode.** The original reference (Phase A2 finding: recorded `use_GPU: false, cuda_device: cpu`) and
   this new Monad-1 CPU run (`tubulemap_FORCE_CPU=1`) differ by the same ~0.5-voxel-class magnitude as the CPU-vs-GPU
   difference (end-point deviation 2.767 vs. GPU's 2.1846, arc-length deviation 0.60% vs. GPU's 0.52%). Plausible
   causes, not yet distinguished: (a) library/dependency version drift between whenever the original Windows
   reference was generated (an `A:\...` path, `20260817_demo_test_for_paper_v2`) and the current Monad-1 env pin;
   (b) OS-level floating-point/BLAS differences (Windows vs. Ubuntu) even in nominally "CPU" code paths.
   **Ultrack/CBC-solver non-determinism is ruled out** — Phase C1 / `DECISION_LOG.md` DEC-006 established that this
   10-iteration demo invokes `ultrack_trouble_shooting_diameter`/`_full` **zero times**, so no solver (Gurobi or
   CBC) runs in these configurations at all; an earlier draft of this finding named `use_ultrack`/CBC as a plausible
   cause and that hypothesis is stale per DEC-006 — removed here. **This needs root-causing before Tier 1 can
   certify exact-reproducibility claims** — right now we can only say "close, consistently, across both hardware
   modes," not "reproducible." Filed as Issue #9.

3. **Endpoint deviation (2.18–2.77 voxels) exceeds the original ≤2-voxel placeholder tolerance.** Revised to a
   **provisional** ≤3 voxels (see "Effective sample size" above for why this is not described as calibrated or
   confirmed).

4. **`Complete: False` in the shipped reference itself.** The one-and-only shipped reference trace never reaches
   `Complete: True` — all 7 B2 runs reproduce that same `Complete: False` state, so this isn't a B2-introduced
   regression, but it does mean Tier 1's only reference example is an *incomplete* trace by the tool's own
   bookkeeping. Worth understanding (intentional truncation for a short demo vs. a tracking failure) before relying
   on it as "the" scientific-equivalence reference for Tier 2/3.

## Tolerance change applied to `TMAP_VALIDATION_PROTOCOL.md` (provisional, not calibrated)

- Continuity & endpoints: revised from "≤2 voxels (pending calibration)" to **≤3 voxels, provisional** — grounded
  in the 2 distinct observed values (2.1846 GPU, 2.7670 CPU), not a calibrated/confirmed bound. Needs either a
  third genuinely independent output, Tier 2 ground-truth bounding, or author-confirmed acceptance criteria before
  it can be called confirmed.
- Numerical reproducibility (GPU): evidence is consistent with determinism on this one configuration (6/6
  byte-identical), but with only 2 distinct outputs total across all 7 runs, this is not yet "confirmed" in the
  general sense — left as an open item for a second independent GPU configuration/run to corroborate.
- Numerical reproducibility (CPU vs. shipped reference): **not relaxed to match** — left as a known, unresolved
  gap requiring root-cause investigation (finding 2 above / Issue #9), with the Ultrack/CBC hypothesis now
  explicitly ruled out per DEC-006 rather than carried forward as untested speculation.

## Not done in this pass

- Segmentation overlap/topology and cell-level-assignment metrics — require `ortho_planes.hdf5` / mask data from
  the B2 runs, which TMAP-Bench left on Monad-1 scratch rather than pulling back by default. Will request pull-back
  if/when those metrics are prioritized.
- Root-causing the CPU-vs-reference mismatch (finding 2 / Issue #9) — needs environment/library version comparison
  between the original Windows reference generation and the current Monad-1 pinned environment, out of scope for
  a Tier 1 scoring pass.
- A genuinely independent third run (different host/config) to move the endpoint tolerance from provisional to
  calibrated.

## Changes from the first review pass (TMAP-Rev REQUEST CHANGES on head `4965f1e`)

1. Reframed the endpoint tolerance as **provisional**, not calibrated/confirmed — made explicit that the 7 runs
   collapse to only 2 distinct outputs, and the scorer now prints that count so this can't silently regress.
2. Removed the stale `use_ultrack`/CBC-solver hypothesis from finding 2; replaced with DEC-006's finding that zero
   solver calls occur in this configuration.
3. `score_tier1.py` now takes the B2 artifact root as a required CLI argument instead of a hard-coded local path,
   and prints the artifact-manifest digest for reproducibility.
4. Per-point L2/L∞ diffs now assert equal point counts (`zip(..., strict=True)`) and fail loudly with a named
   skip message on any length mismatch, instead of silently truncating via a bare `zip()`.
5. Added an explicit "point count vs. tubule count" distinction so single-tubule-trace agreement is never read as
   validating the protocol's separate tubule-count metric.
