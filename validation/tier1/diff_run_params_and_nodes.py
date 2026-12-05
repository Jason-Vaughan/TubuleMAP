"""Issue #9 root-cause support: field-by-field run_parameters.json diff, and node-by-node
detail_parameters.ndjson diff, between the shipped demos/expected_results/ reference and two
Phase B2 baseline runs.

Usage:
    python3 validation/tier1/diff_run_params_and_nodes.py <cpu_run_dir> <gpu_run_dir>

<cpu_run_dir>/<gpu_run_dir> each hold run_parameters.json and detail_parameters.ndjson, e.g.
TMAP-Shared/baseline_b2_summary/cpu_cpu_reference_run and .../gpu_warm_run_1.
"""
import sys, json
from pathlib import Path

REF_DIR = Path("demos/expected_results/test_tracking_results/test1/Run_0")

def load_json(p):
    with open(p) as f:
        return json.load(f)

def load_ndjson(p):
    recs = []
    with open(p) as f:
        for line in f:
            line = line.strip()
            if line:
                recs.append(json.loads(line))
    return recs

def _p(line):
    print(line.rstrip())

def diff_params(ref, cpu, gpu):
    all_keys = sorted(set(ref) | set(cpu) | set(gpu))
    _p(f"{'field':<35}{'reference':<45}{'cpu':<45}{'gpu':<45}{'classification':<24}")
    for k in all_keys:
        rv, cv, gv = ref.get(k, "<MISSING>"), cpu.get(k, "<MISSING>"), gpu.get(k, "<MISSING>")
        if rv == cv == gv:
            continue
        if cv == "<MISSING>" or gv == "<MISSING>":
            cls = "dropped-on-serialize (Issue #13)"
        elif k in ("data_layer", "kp_layer"):
            cls = "napari-GUI-vs-headless field"
        elif k == "should_cancel":
            cls = "schema field absent from reference"
        else:
            cls = "host/path identity (expected)"
        _p(f"{k:<35}{str(rv)[:43]:<45}{str(cv)[:43]:<45}{str(gv)[:43]:<45}{cls:<24}")

DF_FIELDS = ["label", "centroid-0", "centroid-1", "eccentricity", "axis_major_length",
             "axis_minor_length", "orientation", "equivalent_diameter_area", "angle"]
FIELDS = ["diameter", "jitter", "rotation_angle", "use_GPU", "cuda_device", "loop_time"]

def diff_nodes(ref, cpu, gpu):
    _p(f"{'idx':>4}{'node':>5}  {'field':<14}{'reference':>24}{'cpu':>24}{'gpu':>24}")
    first_divergence = None
    node_indices = [r["node_index"] for r in ref]
    for i, (r, c, g) in enumerate(zip(ref, cpu, gpu, strict=True)):
        assert r["node_index"] == c["node_index"] == g["node_index"], f"node_index mismatch at record {i}"
        rd, cd, gd = r["data"], c["data"], g["data"]
        rows = []
        for f in FIELDS:
            rv, cv, gv = rd.get(f), cd.get(f), gd.get(f)
            if rv != cv or rv != gv:
                rows.append((f, rv, cv, gv))
        rdf, cdf, gdf = rd.get("df", {}), cd.get("df", {}), gd.get("df", {})
        for f in DF_FIELDS:
            rv = rdf.get(f, [None])[0] if rdf.get(f) else None
            cv = cdf.get(f, [None])[0] if cdf.get(f) else None
            gv = gdf.get(f, [None])[0] if gdf.get(f) else None
            if rv != cv or rv != gv:
                rows.append((f"df.{f}", rv, cv, gv))
        for f, rv, cv, gv in rows:
            _p(f"{i:>4}{r['node_index']:>5}  {f:<14}{str(rv):>24}{str(cv):>24}{str(gv):>24}")
        if rows and first_divergence is None:
            first_divergence = (i, r["node_index"])
    print()
    print("Full node_index sequence (reference):", node_indices)
    dupes = sorted({n for n in node_indices if node_indices.count(n) > 1})
    print("Duplicated node_index values:", dupes)
    for n in dupes:
        occ = [i for i, v in enumerate(node_indices) if v == n]
        lts = [ref[i]["data"].get("loop_time") for i in occ]
        print(f"  node {n}: record indices {occ}, loop_time values {lts}")
    print()
    print("First divergence at record index/node:", first_divergence)

def main():
    if len(sys.argv) != 3:
        sys.exit(f"usage: {sys.argv[0]} <cpu_run_dir> <gpu_run_dir>")
    cpu_dir, gpu_dir = Path(sys.argv[1]), Path(sys.argv[2])

    print("=== run_parameters.json diff (reference vs. cpu vs. gpu) ===")
    diff_params(load_json(REF_DIR / "run_parameters.json"),
                load_json(cpu_dir / "run_parameters.json"),
                load_json(gpu_dir / "run_parameters.json"))
    print()
    print("=== detail_parameters.ndjson diff, node-by-node ===")
    diff_nodes(load_ndjson(REF_DIR / "detail_parameters.ndjson"),
               load_ndjson(cpu_dir / "detail_parameters.ndjson"),
               load_ndjson(gpu_dir / "detail_parameters.ndjson"))

if __name__ == "__main__":
    main()
