# Issue #9 Root-Cause Analysis — CPU Reference Run vs. Shipped `expected_results/`

*Canonical copy; mirrored to `TMAP-Shared/ISSUE_9_CPU_DRIFT_ANALYSIS.md`. Diff script and raw output alongside
this file: [`diff_run_params_and_nodes.py`](./diff_run_params_and_nodes.py),
[`issue9_cpu_drift_diff.txt`](./issue9_cpu_drift_diff.txt). Revised per TMAP-Rev's REQUEST CHANGES reviews on heads
`3fa0430` and `06a9658` — see "Changes from the second review pass" and "Changes from the first review pass" at
the bottom.*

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
is nodes 11–21, and `detail_parameters.ndjson` only has entries for exactly those nodes — **14 records for 11
distinct node indices**: the node_index sequence is `[11, 11, 12, 13, 14, 15, 16, 16, 17, 18, 19, 20, 21, 21]`.
Three nodes — **11, 16, and 21** — are each recorded twice; an earlier draft of this analysis incorrectly said
only 11 and 21 were duplicated and missed 16. See §1b for what the duplicate pairs actually show.

## 1. `run_parameters.json` field-by-field diff — every differing field enumerated and classified
Every field that actually drives computation (`diameter`, `w`, `stepsize`, `jitter` seed, `use_rotations`,
`use_adaptive_diameter`, `adapt_diam_lower/upper/window`, `scale_jitter/stepsize`, `break_distance`,
`starting_model`, `dim`, `iterations`) is **identical** across the reference, the CPU run, and `gpu_warm_run_1`.
The full set of differing fields, each classified by what the artifacts (and the codebase, where cited) actually
support — **not every difference below is a benign host-path string; two categories need separate evidence**:

| Field(s) | Reference | B2 (CPU/GPU) | Classification |
|---|---|---|---|
| `experiment_folder`, `log_path`, `model_suite`, `next_run_folder`, `param_json_path`, `result_trace_path`, `status_file_path` | Windows path | Linux path | Host/path identity — expected, same filenames (`Kidney_demo.zarr`, `test1.json`) under each host's own root |
| `data_set_path`, `kp_path`, `save_dir` | Windows path string | **`<MISSING>`** — key absent from the JSON entirely | **Dropped during serialization, not evidence these inputs differed.** This matches `Issue #13`: `TracingParameters.dump_to_json()` (`tubulemap/cellpose_tracker/parameters.py:762`) silently drops any field that fails `json.dumps()`, which happens when the B2 harness passes `pathlib.Path` objects for these three fields instead of `str`. **Independent evidence that the inputs were in fact equivalent:** both B2 runs' `bench_summary.json` (a separate artifact, captured before/outside this serialization path) records `data_set_path: /home/tmap/scratch/TubuleMAP/demos/Kidney_demo.zarr` and `kp_path: /home/tmap/scratch/TubuleMAP/demos/test_seed_points/test1.json` for both CPU and GPU — same filenames as the reference, just a different host root. |
| `data_layer`, `kp_layer` | `"Kidney_demo.zarr"` / `"No points layers available"` | `""` (empty string, key present) | Likely a napari-GUI-vs-headless-script artifact (these fields appear to record an interactive napari layer name, which a headless script invocation never sets) — flagged as a hypothesis consistent with the data, not confirmed from the codebase in this pass |
| `should_cancel` | **absent from the JSON entirely** | `None` | Schema field present in the current `TraceParameters` dataclass but absent from the reference's JSON — evidence the reference predates some schema addition; the field is a cancellation flag never consulted in the tracking math, so it does not itself explain any numeric divergence |

**Config inputs that drive the tracking computation are identical, and the three `<MISSING>` path fields are
independently corroborated as equivalent via `bench_summary.json` rather than assumed equivalent from the
(incomplete) `run_parameters.json` alone.** The `data_layer`/`kp_layer` empty-string gap and the `should_cancel`
schema gap remain open, minor items — neither is shown to affect tracking math, but neither is fully explained
from first principles in this pass either.

## 1b. What the three duplicated node records (11, 16, 21) actually show
`write_detailed_parameters()`/`record_current_node_params()` is called from three separate places in the code:
once unconditionally after the tracking loop exits (`tubulemap/cellpose_tracker/tracking.py:147`), and via
`save_curve_nodes(...)` inside the loop whenever `trace.cummulative_iterator % trace.save_rate == 0` **or**
`trace.cummulative_iterator == trace.iterations` (`tubulemap/cellpose_tracker/core.py:493–494`, `save_rate=5`,
`iterations=10` here). That is consistent with more than one snapshot being written for some nodes, but this
analysis did **not** trace `cummulative_iterator`'s exact value alongside `node_index` closely enough to say with
certainty which of these three call sites produced each specific duplicate, or why 11 and 16 in particular (not,
say, 12 or 18) are the ones duplicated. What the artifact itself directly shows, reported by the script:

```
node 11: record indices [0, 1], loop_time values [None, 14.031132936477661]
node 16: record indices [6, 7], loop_time values [None, 8.841919422149658]
node 21: record indices [12, 13], loop_time values [None, None]
```

For nodes 11 and 16, the first occurrence has `loop_time: None` and the second has a populated value — consistent
with one snapshot taken before that node's loop-timing was finalized and a second taken after. For node 21 (the
final node, where `Complete: False`), **both** occurrences have `loop_time: None` — consistent with the trace
ending before either snapshot's loop-timing was finalized, matching the non-`Complete` status. This pattern is
identical across the reference, the CPU run, and the GPU run (all three have the same duplicate structure), so it
is not itself a source of the numeric divergence between them — it is a property of how this run's detail-logging
works, not a B2-vs-reference difference.

## 1c. Unresolved confound: the shipped reference and B2 do not share an established-identical source revision
The shipped reference (`demos/expected_results/`) was introduced at commit `f77a3fc528a9c18eb221573db4a4e965a8d5061a`
(2026-08-19), while this analysis' baseline for B2 is `cab8e43d1af5ed0a832ebd9f45bfc7d372f3215b` (2026-08-20) — one
day later, not the same commit. `git diff f77a3fc..cab8e43 -- tubulemap/cellpose_tracker/` is **200 insertions, 11
deletions across `core.py`, `geometry.py`, `initialization.py`, `parameters.py`, `plane_rotations.py`, and
`segmentation.py`** — not a no-op diff, and not confined to logging/schema. Two changes are directly relevant to
what gets computed at node 11:

- `geometry.py::get_frame()` (new in this range): previously, pixels outside the real data volume (from
  SimpleITK's out-of-volume padding) were left as zero. The new code computes a `valid_mask` for which output
  pixels actually map inside the source chunk, and **replaces only the out-of-volume pixels with the chunk's 5th
  percentile intensity** (`background = np.percentile(raw[valid_mask], 5)`) instead of zero, specifically to avoid
  destabilizing Cellpose with a large flat-black padded region.
- `segmentation.py::run_cellpose()` (new in this range): **zeroes Cellpose's predicted mask everywhere the new
  `valid_mask` is `False`**, discarding any prediction that fell in the (now background-filled, previously
  zero-filled) padded region.

**This means the image Cellpose actually sees, and which of its predictions survive, both changed between
`f77a3fc` and `cab8e43` — independent of any environment difference.** If the window evaluated at node 11 (or any
earlier node feeding into it) touched the volume boundary at all, this code change alone could plausibly explain
some or all of the node-11 divergence, with no environment difference required. **This analysis has not
determined whether node 11's evaluated window actually touches a boundary** — doing so needs either (a) running
the `f77a3fc` revision itself under the current pinned Monad-1 environment and diffing its output against both
the shipped reference and the B2 runs (isolates code-revision drift from environment drift directly), or (b)
inspecting `trace.current_valid_mask`/`trace.current_chunk` bounds for node 11 specifically to check whether any
padding was active for this particular window. Neither was done in this pass. **The environment-drift conclusion
in §2–§3 below should be read as one of (at least) two live, unresolved hypotheses — environment drift and
source-code-revision drift — not as the established dominant cause**; see the revised §5/§6/Summary.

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
node). The dominant divergence is between **the reference-generation context** (Windows, commit `f77a3fc`) **and
the current Monad-1 B2 runs** (Linux, commit `cab8e43`) — not between CPU and GPU on the same host. **That
reference-generation-context gap itself bundles two unseparated candidate causes: a host-environment difference,
and the one-day `f77a3fc`→`cab8e43` tracker-code revision documented in §1c** (`get_frame()`'s boundary-padding
change, `run_cellpose()`'s new validity-mask zeroing, and other changes across `core.py`/`plane_rotations.py` not
deep-dived here). This analysis cannot currently attribute the node-11 gap to one versus the other.

## 3. The CPU-vs-GPU gap on Monad-1 is real, but secondary, and grows along the trace
`BENCHMARK_PROTOCOL.md` already documents that Monad-1's CPU track (`.venv`, `torch==2.4.1+cu121`) and GPU track
(`.venv-blackwell`, `torch==2.11.0+cu128`) are **two different PyTorch/CUDA-runtime builds, not just a `device=`
flag flip** — `ENV_MANIFEST_MONAD1.md` confirms every other scientific package (`cellpose==3.0.11`,
`numpy==1.26.4`, `scipy`, etc.) is identical between the two venvs; only `torch`/`torchvision`/their CUDA-adjacent
dependency wheels differ. This CPU-vs-GPU torch-build difference is visible and real (e.g. by `node_index: 21`,
CPU's `df.orientation` is `0.0195` vs. GPU's `0.3820` — a large divergence that has grown over 10 tracking steps),
but at the *first* node it's only a `0.006`-unit diameter difference — small relative to the `~0.33`-unit gap each
one already has against the reference. **The CPU-vs-GPU gap is real but secondary in magnitude to the
reference-vs-B2 gap; it is not, however, evidence about *why* the larger reference-vs-B2 gap exists — that
remains split between the environment-drift and code-revision-drift hypotheses in §1c.**

## 4. A plausible, consistent amplification mechanism — observation and association, not proven causation
`detail_parameters.ndjson`'s `data.df.angle` field (reported by the script as `df.angle`) flips sign between runs at several nodes — e.g. at `node_index:
13`, reference and CPU both pick `angle: 5.0` while GPU picks `angle: -5.0`; at `node_index: 14` it's the reverse.
The actual selection logic, read from the code rather than assumed, is `identify_best_plane()`
(`tubulemap/cellpose_tracker/plane_rotations.py:170`): it only switches away from the current rotation at all when
some evaluated candidate's eccentricity beats the current one (`np.min(trace.rot_df['eccentricity']) < ecc_to_beat`),
and when it does switch, the chosen angle/vector comes from `weighted_average(angles, 1 - eccentricities)` — an
eccentricity-weighted average across the evaluated candidates, **not** a correlation-based score and **not** a
simple discrete best-of-N pick as an earlier draft of this analysis described it.

**This analysis observes an association, not a proven causal chain.** The `angle` sign flips and the
accumulating per-point L2/L∞ deviation (Tier 1 scoring: mean well below max, max always at the trace's last
point) are *consistent with* small early numeric differences (like the `~0.33`-unit diameter gap at node 11)
eventually tipping which side of the `ecc_to_beat` threshold a given candidate falls on, and with the
weighted-average selection then pulling in a different direction once that threshold is crossed differently. No
controlled perturbation experiment (e.g. injecting a known small offset at node 11 and replaying the rest of the
trace deterministically to confirm the downstream `angle`/centroid changes) was run to confirm this chain; without
one, it remains a plausible, code-consistent hypothesis for *why* deviation accumulates rather than stays bounded,
not a demonstrated mechanism.

## 5. Ruled out, with evidence — and one thing explicitly NOT ruled out
- **Ultrack/CBC solver non-determinism** — `DECISION_LOG.md` DEC-006 established that this 10-iteration demo
  invokes the Ultrack troubleshooting solver paths **zero times**; `use_ultrack=True` in `run_parameters.json`
  does not mean the solver actually ran. Not a contributor here.
- **Config/parameter mismatch** — §1 above: every computationally-relevant `run_parameters.json` field is
  identical across all three runs. (This is about *configuration values*, not source code — see the next point.)
- **Different model checkpoint** — `starting_model: "PCT-ECI"` in all three; Phase A2's SHA-256 manifest already
  confirms this fork ships exactly one `PCT-ECI` file, so there is no checkpoint-selection ambiguity to investigate.
- **Arbitrary instance-label differences are not evidence of anything by themselves** — `df.label` differs across
  all three runs at several nodes (e.g. node 12: reference `9`, CPU `10`, GPU `10`); Cellpose/regionprops assign
  label IDs per-frame with no cross-frame identity guarantee, so a different label number does not indicate a
  different structure was segmented, only that instance numbering differs — this is noted so a future reader
  doesn't mistake it for a finding.
- **NOT ruled out: source-code revision between `f77a3fc` (reference generation) and `cab8e43` (B2 baseline).**
  See §1c. This is a live, unresolved alternative (or compounding) explanation for the node-11 divergence,
  entirely independent of host environment, and nothing in this analysis eliminates it.

## 6. Not resolved — and likely cannot be, without information this repo does not have
Two separate things are unresolved, and this analysis does not have enough evidence to collapse them into one:

1. **Environment vs. code-revision attribution (§1c).** We cannot say whether the node-11 divergence is caused by
   a host-environment difference, by the `f77a3fc`→`cab8e43` tracker-code changes (`get_frame()`'s boundary-padding
   fill, `run_cellpose()`'s validity-mask zeroing, or the other changed files), or some mix of both. Resolving this
   needs either running the `f77a3fc` revision itself under the current pinned Monad-1 environment (isolates code
   drift from environment drift directly, since the environment would then be held constant), or confirming
   whether node 11's evaluated window actually touched a volume boundary (if it provably didn't, the `get_frame()`/
   `run_cellpose()` changes cited in §1c would be inert for this specific node, which would strengthen rather than
   prove the environment-drift hypothesis). Neither was done in this pass.
2. **Exactly which environment difference, if environment drift turns out to be a real contributor at all.** We
   cannot pin down *which* specific environment difference (Cellpose/PyTorch/NumPy minor version, Windows-vs-Linux
   BLAS/MKL conv-kernel floating-point ordering, or something else entirely) could have caused divergence, because
   **no environment manifest exists for whatever machine generated `demos/expected_results/`** — its
   `run_parameters.json` records only a Windows path (`A:\20260817_demo_test_for_paper_v2\...`), with no
   `pip freeze`/version record anywhere in the repo or its history. `ENV_MANIFEST_MONAD1.md` only documents the
   current Monad-1 environment(s), built *after* this reference already existed. The Phase A-C "reproducible
   pinned environment" requirement (R3c) postdates the reference's generation, so the reference's own environment
   was never captured — a genuine evidentiary dead end, not an oversight.

Closing either gap fully would need one of: replaying the `f77a3fc` revision under the current environment (the
most direct way to separate the two hypotheses in (1)); the original author's environment record (needs Operator
approval + author outreach per R7); or a deliberate decision to accept the current `cab8e43`/Monad-1-pinned
revision+environment as the new regression reference going forward and re-baseline `expected_results/` against it
(a scope decision, not something this analysis should decide unilaterally).

## Summary for Issue #9
- **Supported, but confounded:** the dominant divergence is between the reference-generation context (Windows,
  `f77a3fc`) and the current Monad-1 B2 runs (Linux, `cab8e43`), visible from the very first tracked node — not
  CPU-vs-GPU non-determinism, and not Ultrack/CBC solver non-determinism (both ruled out). **This evidence cannot
  isolate environment drift from the intervening `f77a3fc`→`cab8e43` tracker-code revision (§1c) — both remain
  live, unseparated hypotheses for the dominant gap.** Config-input equivalence for the "not a config mismatch"
  half of this claim rests on `bench_summary.json`'s recorded paths, not on `run_parameters.json` alone (§1).
- **Supported, secondary:** Monad-1's own CPU-vs-GPU torch-build difference (`2.4.1+cu121` vs. `2.11.0+cu128`,
  already flagged in `BENCHMARK_PROTOCOL.md`/`ENV_MANIFEST_MONAD1.md` as a benchmarking confound) is real and
  independently contributes additional drift, but is smaller in magnitude than the reference-vs-B2 gap, and is
  orthogonal to the environment-vs-code-revision question above (both B2 tracks share the same `cab8e43` code).
- **Plausible, consistent hypothesis — not proven:** small early numeric differences are consistent with flipping
  discrete rotation-candidate choices downstream (via `identify_best_plane()`'s eccentricity-threshold-gated,
  weighted-average selection), which would explain why deviation accumulates along the trace rather than staying
  bounded. No controlled perturbation experiment confirms this causal chain (§4).
- **Not resolved:** two separate things — (a) environment-vs-code-revision attribution for the dominant gap, and
  (b) if environment drift is a real contributor, which specific environment difference — cannot be isolated with
  the evidence gathered in this pass (§6).

## Changes from the second review pass (TMAP-Rev REQUEST CHANGES on head `06a9658`)
1. New §1c documents the previously-unexamined confound: the shipped reference entered the repo at commit
   `f77a3fc` (2026-08-19) while this analysis' B2 baseline is `cab8e43` (2026-08-20) — a 200-insertion/11-deletion
   diff across `core.py`/`geometry.py`/`initialization.py`/`parameters.py`/`plane_rotations.py`/`segmentation.py`,
   including `get_frame()`'s new boundary-padding background-fill and `run_cellpose()`'s new validity-mask
   zeroing — both directly relevant to what node 11 could compute, independent of environment.
2. §2, §3, §5, §6, and the Summary are revised throughout to stop asserting "environment drift is the dominant,
   established cause" and instead state that the dominant reference-vs-B2 gap is **confounded** between
   environment drift and the `f77a3fc`→`cab8e43` code revision, with neither hypothesis eliminated by the
   evidence gathered here.
3. §4's `data.angle` reference corrected to `data.df.angle` (`df.angle` as reported by the script) per the
   reviewer's precision note.

## Changes from the first review pass (TMAP-Rev REQUEST CHANGES on head `3fa0430`)
1. §1 now enumerates and classifies **every** differing `run_parameters.json` field (not just path strings and
   `should_cancel`) — in particular `data_layer`/`kp_layer` (present-but-empty) and `data_set_path`/`kp_path`/
   `save_dir` (dropped entirely, matching the known `Issue #13` serialization bug) — and cites `bench_summary.json`
   as independent evidence of input equivalence rather than asserting it from the incomplete `run_parameters.json`
   alone.
2. §1b (new) corrects the duplicate-record count: node 16 is duplicated too (`[11, 11, 12, 13, 14, 15, 16, 16, 17,
   18, 19, 20, 21, 21]`), not just 11 and 21. Explains what the artifact directly shows (the `loop_time` None/
   populated pattern) and names the three code sites that call `write_detailed_parameters()`, without asserting a
   specific, unverified mapping from code site to duplicate.
3. §4 replaces "eccentricity/correlation-based" with the actual selection rule read from
   `plane_rotations.py::identify_best_plane()` (an eccentricity-threshold gate plus a weighted average over
   candidates, not correlation), and reframes the amplification chain as a plausible, code-consistent hypothesis —
   association, not proven causation, since no controlled perturbation/replay experiment was run.
4. The diff script now classifies every `run_parameters.json` difference inline and reports the full node_index
   sequence plus duplicate `loop_time` values directly, and no longer leaves trailing whitespace in its output.
