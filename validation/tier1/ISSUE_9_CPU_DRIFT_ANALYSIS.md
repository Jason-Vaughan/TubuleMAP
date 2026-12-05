# Issue #9 Root-Cause Analysis — CPU Reference Run vs. Shipped `expected_results/`

*Canonical copy; mirrored to `TMAP-Shared/ISSUE_9_CPU_DRIFT_ANALYSIS.md`. Diff script and raw output alongside
this file: [`diff_run_params_and_nodes.py`](./diff_run_params_and_nodes.py),
[`issue9_cpu_drift_diff.txt`](./issue9_cpu_drift_diff.txt).*

Baseline SHA: `cab8e43d1af5ed0a832ebd9f45bfc7d372f3215b`. Compares the shipped
`demos/expected_results/test_tracking_results/test1/Run_0/` reference against Phase B2's
`baseline_b2_summary/cpu_cpu_reference_run/` and `baseline_b2_summary/gpu_warm_run_1/`, field-by-field and
node-by-node, per TMAP-PM's dispatch for Issue #9.

## Method
1. Diffed `run_parameters.json` field-by-field across all three.
2. Walked `detail_parameters.ndjson` record-by-record (node 11 through 21 — the only nodes this run actually
   computes; see "What `Starting_Points.json` vs. tracked nodes means" below) comparing `diameter`, `jitter`,
   `rotation_angle`, `use_GPU`/`cuda_device`, `loop_time`, and every `df` (regionprops) field, to find the exact
   first point of divergence.
3. Cross-checked against `BENCHMARK_PROTOCOL.md`/`ENV_MANIFEST_MONAD1.md`/`DECISION_LOG.md` for already-known
   environment facts before forming any new hypothesis.

## What `Starting_Points.json` vs. tracked nodes means (context for reading the diff below)
`Starting_Points.json` ships 11 seed points (indices 0–10). `result_trace.json`'s 22 points are those 11 seeds
followed by 11 newly-tracked points (indices 11–21), confirmed by `mesh_generation_report.json`'s
`missing_indices_before: [0..10, 21]` / `mask_indices_before: [11..20]`. **This is also why the earlier Tier 1
scoring found the start point matches with exactly 0.0000 voxel deviation in all 7 B2 runs — it's copied
verbatim from the seed file, never computed.** The only run output that exercises the tracking algorithm at all
is nodes 11–21, and `detail_parameters.ndjson` only has entries for exactly those nodes (14 records: 11–21, with
11 and 21 each appearing twice — first-attempt and final-accepted snapshots).

## 1. `run_parameters.json` field-by-field diff
Every field that actually drives computation (`diameter`, `w`, `stepsize`, `jitter` seed, `use_rotations`,
`use_adaptive_diameter`, `adapt_diam_lower/upper/window`, `scale_jitter/stepsize`, `break_distance`,
`starting_model`, `dim`, `iterations`) is **identical** across the reference, the CPU run, and `gpu_warm_run_1`.
The only differing fields are expected host-path strings (`A:\...` Windows path vs. `/home/tmap/scratch/...`
Monad-1 paths) and one schema field, `should_cancel`, present (`None`) in both B2 runs but absent entirely from
the reference's `run_parameters.json` — i.e. the `TraceParameters` schema gained a field at some point between
whenever the reference was generated and now, though this field is a cancellation flag never consulted during
tracking math, so it does not itself explain any numeric divergence; it is only evidence that the reference's
generation environment predates some (functionally inert, for this purpose) schema change. **Config inputs are
not the cause — the divergence must originate inside the tracking/segmentation computation itself.**

## 2. First point of divergence: immediate, at node 11 (the very first tracked node) — not accumulated drift
Walking `detail_parameters.ndjson` record-by-record, the reference and both B2 runs (CPU and GPU) **already
disagree at the first record** (`node_index: 11`, the first newly-tracked point):

| Field | Reference | CPU (Monad-1, `.venv`, torch 2.4.1+cu121) | GPU warm_1 (Monad-1, `.venv-blackwell`, torch 2.11.0+cu128) |
|---|---|---|---|
| `diameter` | 104.82808190261373 | 105.16377898510072 | 105.15800841350847 |
| `jitter` (= `round(diameter)`) | 104 | 105 | 105 |
| `df.centroid-0` | 248.95446844557392 | 248.79644351464435 | 248.83479807491108 |
| `df.centroid-1` | 240.39803049555275 | 238.81474895397488 | 238.71291065076375 |
| `df.eccentricity` | 0.8104614847323673 | 0.8184159864150283 | 0.8196100638854829 |
| `df.orientation` | 1.501436454912347 | 1.5164214721107254 | 1.5174336996007578 |

**The CPU run and the GPU run agree with each other far more closely than either agrees with the reference** —
e.g. `diameter` differs between CPU and GPU by only `0.006` at this node, but both differ from the reference by
`~0.33`. This is the key piece of evidence: whatever the dominant source of divergence is, it is **not** primarily
the CPU-vs-GPU / `torch==2.4.1+cu121`-vs-`2.11.0+cu128` split within Monad-1 (that split is real — see §3 below —
but it's an order of magnitude smaller than the reference-vs-Monad-1 gap present from the very first computed
node). The dominant divergence is between **wherever/whenever the Windows reference was generated** and **the
current Monad-1 environment**, not between CPU and GPU on the same host.

## 3. The CPU-vs-GPU gap on Monad-1 is real, but secondary, and grows along the trace
`BENCHMARK_PROTOCOL.md` already documents that Monad-1's CPU track (`.venv`, `torch==2.4.1+cu121`) and GPU track
(`.venv-blackwell`, `torch==2.11.0+cu128`) are **two different PyTorch/CUDA-runtime builds, not just a `device=`
flag flip** — `ENV_MANIFEST_MONAD1.md` confirms every other scientific package (`cellpose==3.0.11`,
`numpy==1.26.4`, `scipy`, etc.) is identical between the two venvs; only `torch`/`torchvision`/their CUDA-adjacent
dependency wheels differ. This CPU-vs-GPU torch-build difference is visible and real (e.g. by `node_index: 21`,
CPU's `df.orientation` is `0.0195` vs. GPU's `0.3820` — a large divergence that has grown over 10 tracking steps),
but at the *first* node it's only a `0.006`-unit diameter difference — small relative to the `~0.33`-unit gap each
one already has against the reference. **Both confounds are real; the reference-vs-Monad-1 gap is the dominant
one, and the CPU-vs-GPU gap is a secondary, independently-real effect layered on top.**

## 4. Mechanism for why a 0.3-unit diameter difference becomes a 2+ voxel endpoint divergence
`detail_parameters.ndjson`'s `data.angle` field (one of the rotation-search candidates evaluated per step) flips
sign between runs at several nodes — e.g. at `node_index: 13`, reference and CPU both pick `angle: 5.0` while GPU
picks `angle: -5.0`; at `node_index: 14` it's the reverse. This is consistent with the rotation-search step
choosing between a small number of discrete candidate angles by comparing a continuous score (eccentricity/
correlation-based); a small numeric perturbation (like the `~0.33`-unit diameter difference at node 11) is enough
to flip which discrete candidate wins at a later step, and once the chosen rotation differs, every subsequent
centroid computed from a differently-rotated search window diverges further. This explains the Tier 1 scoring
finding that per-point L2/L∞ deviation **accumulates along the trace** (mean well below max, max always at the
last point) — it is cumulative drift from early, small, environment-driven numeric differences being amplified by
discrete decision points in the tracking loop, not steadily-growing floating-point noise.

## 5. Ruled out, with evidence
- **Ultrack/CBC solver non-determinism** — `DECISION_LOG.md` DEC-006 established that this 10-iteration demo
  invokes the Ultrack troubleshooting solver paths **zero times**; `use_ultrack=True` in `run_parameters.json`
  does not mean the solver actually ran. Not a contributor here.
- **Config/parameter mismatch** — §1 above: every computationally-relevant `run_parameters.json` field is
  identical across all three runs.
- **Different model checkpoint** — `starting_model: "PCT-ECI"` in all three; Phase A2's SHA-256 manifest already
  confirms this fork ships exactly one `PCT-ECI` file, so there is no checkpoint-selection ambiguity to investigate.
- **Arbitrary instance-label differences are not evidence of anything by themselves** — `df.label` differs across
  all three runs at several nodes (e.g. node 12: reference `9`, CPU `10`, GPU `10`); Cellpose/regionprops assign
  label IDs per-frame with no cross-frame identity guarantee, so a different label number does not indicate a
  different structure was segmented, only that instance numbering differs — this is noted so a future reader
  doesn't mistake it for a finding.

## 6. Not resolved — and likely cannot be, without information this repo does not have
We cannot pin down *which* specific environment difference (Cellpose/PyTorch/NumPy minor version, Windows-vs-Linux
BLAS/MKL conv-kernel floating-point ordering, or something else entirely) caused the `~0.33`-unit diameter
difference at node 11, because **no environment manifest exists for whatever machine generated
`demos/expected_results/`** — its `run_parameters.json` records only a Windows path
(`A:\20260817_demo_test_for_paper_v2\...`), with no `pip freeze`/version record anywhere in the repo or its
history. `ENV_MANIFEST_MONAD1.md` only documents the current Monad-1 environment(s), built *after* this reference
already existed. This is a genuine evidentiary dead end, not an oversight — the Phase A-C "reproducible pinned
environment" requirement (R3c) postdates the reference's generation, so the reference's own environment was never
captured. Closing this gap for good would need either the original author's environment record (needs Operator
approval + author outreach per R7) or accepting the current Monad-1-pinned environment as the new regression
reference going forward and re-baselining `expected_results/` against it (a scope decision, not something this
analysis should decide unilaterally).

## Summary for Issue #9
- **Supported, strong evidence:** the dominant divergence source is an environment difference between the
  original (Windows) reference-generation host and the current Monad-1-pinned environment, visible from the very
  first tracked node — not CPU-vs-GPU non-determinism, and not Ultrack/CBC solver non-determinism (ruled out).
- **Supported, secondary:** Monad-1's own CPU-vs-GPU torch-build difference (`2.4.1+cu121` vs. `2.11.0+cu128`,
  already flagged in `BENCHMARK_PROTOCOL.md`/`ENV_MANIFEST_MONAD1.md` as a benchmarking confound) is real and
  independently contributes additional drift, but is smaller in magnitude than the reference-vs-Monad-1 gap.
- **Mechanism, supported:** small early numeric differences flip discrete rotation-candidate choices downstream,
  which is why the deviation accumulates along the trace rather than staying bounded.
- **Not resolved:** the exact environment-level cause (which library, which version, which platform
  floating-point behavior) cannot be isolated without an environment manifest for the original reference
  generation, which does not exist and predates this project's reproducibility requirements.
