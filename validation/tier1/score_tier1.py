"""Tier 1 scoring: compare Phase B2 baseline result_trace.json outputs against
demos/expected_results/test_tracking_results/test1/Run_0/result_trace.json.

Usage:
    python3 validation/tier1/score_tier1.py <b2_artifact_root>

<b2_artifact_root> is the directory holding one subdirectory per run (each with its own
result_trace.json/run_parameters.json), e.g. TMAP-Shared/baseline_b2_summary/. Its
artifact-manifest digest (SHA-256 of artifact_manifest_sha256.txt itself, covering the
Monad-1-resident run.log/ortho_planes.hdf5/test1_status.json files that manifest lists)
should be recorded alongside any report generated from this script's output, so a reviewer
can confirm which artifact set was scored — see PHASE_B2_TIER1_VALIDATION.md.
"""
import sys, json, math, hashlib
from pathlib import Path

REF = Path("demos/expected_results/test_tracking_results/test1/Run_0/result_trace.json")
REF_PARAMS = Path("demos/expected_results/test_tracking_results/test1/Run_0/run_parameters.json")

def load(p):
    with open(p) as f:
        return json.load(f)

def arc_length(points):
    total = 0.0
    for a, b in zip(points, points[1:]):
        total += math.dist(a, b)
    return total

def endpoints(points):
    return points[0], points[-1]

def main():
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} <b2_artifact_root>")
    b2_root = Path(sys.argv[1])
    manifest = b2_root / "artifact_manifest_sha256.txt"
    if manifest.exists():
        print(f"B2 artifact root: {b2_root}")
        print(f"artifact_manifest_sha256.txt digest: {hashlib.sha256(manifest.read_bytes()).hexdigest()}")
        print()

    ref = load(REF)
    ref_points = ref["points"]
    ref_axes = ref["point_axes"]
    ref_complete = ref["Complete"]
    ref_len = arc_length(ref_points)
    ref_start, ref_end = endpoints(ref_points)

    print(f"REFERENCE (demos/expected_results, baseline cab8e43): {len(ref_points)} points, "
          f"axes={ref_axes}, Complete={ref_complete}, arc_length={ref_len:.4f}")
    print(f"  start={ref_start}")
    print(f"  end  ={ref_end}")
    print()

    runs = sorted(d for d in b2_root.iterdir() if d.is_dir())
    rows = []
    for run_dir in runs:
        rt_path = run_dir / "result_trace.json"
        rt = load(rt_path)
        pts = rt["points"]
        axes = rt["point_axes"]
        complete = rt["Complete"]
        n = len(pts)
        # Point count (how many nodes this one seeded trace has) is distinct from tubule
        # count (how many separate tubules were traced) — this demo seeds exactly one
        # tubule, so n here never exercises the protocol's tubule-count metric.
        length = arc_length(pts)
        start, end = endpoints(pts)
        start_dev = math.dist(start, ref_start) if n else float("nan")
        end_dev = math.dist(end, ref_end) if n else float("nan")
        rel_len_dev = abs(length - ref_len) / ref_len * 100 if ref_len else float("nan")
        h = hashlib.sha256(rt_path.read_bytes()).hexdigest()
        exact_byte_match = (h == hashlib.sha256(REF.read_bytes()).hexdigest())
        rows.append(dict(
            run=run_dir.name, n_points=n, axes_match=(axes == ref_axes),
            complete=complete, arc_length=length, rel_len_dev_pct=rel_len_dev,
            start_dev_vox=start_dev, end_dev_vox=end_dev,
            sha256=h, exact_byte_match=exact_byte_match, points=pts,
        ))

    hdr = (f"{'run':<22}{'n':>4}{'axes_ok':>8}{'complete':>9}{'len':>10}{'rel_dev%':>9}"
           f"{'start_dev':>11}{'end_dev':>9}{'exact_match':>12}")
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        print(f"{r['run']:<22}{r['n_points']:>4}{str(r['axes_match']):>8}{str(r['complete']):>9}"
              f"{r['arc_length']:>10.3f}{r['rel_len_dev_pct']:>9.4f}{r['start_dev_vox']:>11.4f}"
              f"{r['end_dev_vox']:>9.4f}{str(r['exact_byte_match']):>12}")

    print()
    print("Pairwise GPU-run byte-identical check (6 GPU runs: cold + 5 warm):")
    gpu_hashes = {r["run"]: r["sha256"] for r in rows if r["run"].startswith("gpu_")}
    distinct = set(gpu_hashes.values())
    print(f"  {len(gpu_hashes)} GPU runs -> {len(distinct)} distinct result_trace.json hash(es)")
    for name, h in gpu_hashes.items():
        print(f"    {name}: {h}")
    cpu_row = next(r for r in rows if r["run"] == "cpu_cpu_reference_run")
    distinct_outputs = distinct | {cpu_row["sha256"]}
    print(f"  Effective distinct outputs across all 7 runs: {len(distinct_outputs)} "
          f"(1 CPU + 1 GPU result repeated 6x) — any tolerance derived from this sample")
    print(f"  must be reported as provisional, not calibrated/confirmed, until more than")
    print(f"  {len(distinct_outputs)} distinct outputs exist.")

    print()
    print(f"CPU run vs demos/expected_results reference — exact byte match: {cpu_row['exact_byte_match']}")

    ref_params = load(REF_PARAMS)
    print()
    print("Metadata/units fields (run_parameters.json) — reference vs B2 runs:")
    fields = ["run_level_scale_zyx", "run_level_translation_zyx", "data_layer", "dim", "diameter", "iterations"]
    print(f"  reference: " + ", ".join(f"{f}={ref_params.get(f)}" for f in fields))
    for run_dir in runs:
        rp = load(run_dir / "run_parameters.json")
        print(f"  {run_dir.name}: " + ", ".join(f"{f}={rp.get(f)}" for f in fields))

    print()
    print("Per-point coordinate L2/Linf diffs vs. reference (index-aligned):")
    for r in rows:
        pts = r["points"]
        if len(pts) != len(ref_points):
            # Fail explicitly rather than silently truncate via zip() — a length
            # mismatch here is itself a Tier 1 finding, not something to average past.
            print(f"  {r['run']:<22} SKIPPED — point count {len(pts)} != reference "
                  f"{len(ref_points)}; index-aligned L2/Linf is not meaningful on "
                  f"unequal-length sequences")
            continue
        pairs = list(zip(pts, ref_points, strict=True))
        l2s = [math.dist(a, b) for a, b in pairs]
        linfs = [max(abs(a[i] - b[i]) for i in range(3)) for a, b in pairs]
        print(f"  {r['run']:<22} L2  mean={sum(l2s)/len(l2s):.4f}  max={max(l2s):.4f}  "
              f"Linf mean={sum(linfs)/len(linfs):.4f}  max={max(linfs):.4f}")

if __name__ == "__main__":
    main()
