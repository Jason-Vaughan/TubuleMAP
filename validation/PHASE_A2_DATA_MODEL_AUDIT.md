# Phase A2 — Data & Model License/Provenance Audit

Baseline SHA: `cab8e43d1af5ed0a832ebd9f45bfc7d372f3215b` (fork `Jason-Vaughan/TubuleMAP`, upstream `Davidrbr95/TubuleMAP`).
Scope: GitHub Issue #2. Checked out and audited in place in this clone (`TMAP-Val`), no modification to `TMAP-Baseline` or upstream.

## 1. License & provenance — data and models, independent of the MIT code license

- `LICENSE` is standard MIT, copyright University of Washington. Its grant text covers "this software and associated
  documentation files" — it contains **no explicit statement** that it also covers the bundled imaging data
  (`demos/Kidney_demo.zarr`, `demos/expected_results/`) or the 9 bundled Cellpose model weight files. Because the
  data and weights are tracked in the same repository, MIT's literal text arguably reaches them, but this is an
  inference, not a declared position — `README.md` and `pyproject.toml` are silent on data/model licensing, and
  there is no `CITATION`/`CITATION.cff`, no DOI/Zenodo record, and no data-availability statement anywhere in the
  checkout (`grep -ril` for license/citation/DOI/CC-BY terms across `*.md`/`*.py`/`*.toml`/`*.txt` hits nothing
  outside `pyproject.toml`'s own MIT classifier and `CLAUDE.md`).
- `README.md`'s abstract states the demo derives from "~1-millimeter-thick kidney slab" mouse tissue imaged by
  lightsheet microscopy after tissue clearing, authored at University of Washington — but gives no animal-welfare
  (IACUC) reference, no imaging-core citation, and no statement of what, if anything, a third party is permitted
  to do with the raw imaging data itself.
- All 9 model files (`tubulemap/cellpose_tracker/models/{PCT-ECI,TAL-ECI,Thinlimb-ECI}`,
  `tubulemap/cellpose_tracker/bkmodels/{CUBICcortex,CUBICcortex2,FLARE_cortex,TAL,TAL-Cortex-ECI,medulla-Eci}`) are
  PyTorch zip-archive checkpoints (`archive/data.pkl` + tensor blobs). Inspecting `data.pkl`'s pickle opcodes
  (string-scanned, not unpickled/executed) shows only a Cellpose-architecture `OrderedDict` of conv/resnet weights
  plus `diam_mean`/`diam_labels` scalars — **no embedded metadata, author string, dataset name, or license tag**.
  Provenance of what each model was trained on is not recoverable from the files themselves.
- **Gap requiring author agreement** (per seat boundary #510 and governance R7): neither the training-data
  provenance nor an explicit license grant for the 9 models or the 2 demo datasets (`Kidney_demo.zarr`,
  `expected_results/`) is documented in-repo. This should be raised with the upstream author (David Brenes /
  University of Washington) before any public reuse, redistribution, or performance claim involving these specific
  assets — this audit does **not** reach out to the author; that step needs explicit Operator approval per R7.

## 2. SHA-256 manifests

Full manifest (4,716 file hashes) committed at
[`validation/manifests/sha256_manifest_baseline_cab8e43.txt`](./manifests/sha256_manifest_baseline_cab8e43.txt),
generated at baseline SHA `cab8e43d1af5ed0a832ebd9f45bfc7d372f3215b`. Covers, by section:

| Asset | Files hashed | On-disk size |
|---|---|---|
| `demos/Kidney_demo.zarr` | input, 3 OME-Zarr multiscale levels (0/1/2) | 885 MB |
| `demos/test_seed_points/test1.json` | 1 | — |
| `demos/expected_results/` (incl. `mesh_mesh_mask.zarr`, `test_tracking_results/test1/`) | — | 22 MB |
| `tubulemap/cellpose_tracker/models/` (3 models) | — | 76 MB |
| `tubulemap/cellpose_tracker/bkmodels/` (6 models) | — | 152 MB |

All of these large binary assets are currently tracked directly in git (no Git LFS, no `.gitattributes`) — this is
pre-existing upstream/fork repo state, not something introduced by this audit. It is flagged here because it
conflicts with the project's own data-governance rule (R7: "Store large artifacts … outside Git with manifests +
SHA-256 hashes only"); fixing it (migrating to LFS or external storage) is out of scope for Issue #2 and would be a
separate, consciously-scoped change given it rewrites tracked history for ~1.1 GB of files.

## 3. `demos/expected_results/` structure, formats, metadata

```
demos/expected_results/
├── mesh_mesh_mask.zarr/                      # OME-Zarr v0.4, 4 multiscale levels (0-3), axes z,y,x
└── test_tracking_results/test1/
    ├── Run_0/
    │   ├── run_parameters.json               # full run config snapshot (paths, model, iteration count, GPU flags…)
    │   ├── Starting_Points.json              # {"points": [[z,y,x], …], "point_axes": ["z","y","x"]}
    │   ├── result_trace.json                 # {"points": [...], "point_axes": [...], "Complete": bool} — final trace
    │   ├── detail_parameters.ndjson           # one JSON object per tracked node: node_index, timestamp, full
    │   │                                       # parameter snapshot incl. per-step centroid/eccentricity/diameter
    │   │                                       # (regionprops-style `df` block), source zarr metadata, GPU/CPU flag
    │   └── ortho_planes.hdf5                  # per-node orthogonal-plane image/mask crops (binary, not yet
    │                                           # schema-dumped — HDF5 group/dataset layout TBD for Tier-1 scoring)
    └── mesh/
        ├── Run_0_result_trace_mesh.obj         # reconstructed 3D mesh (Wavefront OBJ)
        └── mesh_generation_report.json         # points_count, mask/missing/generated/failed indices, merge stats
└── test_tracking_results/test1_status.json    # {"status":"done","iteration":10,"total_iterations":10,"diameter":…,
                                                  # "model":"PCT-ECI","timestamp":…}
```

**Metadata / voxel-spacing / orientation finding (scientific-equivalence gap):**
`demos/Kidney_demo.zarr/.zattrs` declares OME-NGFF v0.4 multiscale metadata with explicit physical units
(`axes: t[ms], c, z/y/x[micrometer]`) and per-level scale/translation transforms (level 0 scale `[1,1,1,1,1]`,
level 1 `[1,1,2,2,2]`, level 2 `[1,1,4,4,4]` — i.e. the demo volume is nominally **1 µm isotropic** in z/y/x at full
resolution). By contrast, `demos/expected_results/mesh_mesh_mask.zarr/.zattrs` declares its multiscale axes unit as
**`"pixel"`**, not `micrometer`, with no `translation` entries — physical voxel spacing from the input is **not
carried through** to the expected mask output's own metadata. `run_parameters.json` / `detail_parameters.ndjson`
do separately retain `scale_zyx`/`translation_zyx` provenance from the source zarr, so spacing *can* be
reconstructed by cross-referencing the run parameters, but the output zarr's own metadata does not self-describe
its physical units. This is exactly the kind of "preserve physical units, voxel spacing, orientation, labels, and
metadata" gap R5/#510 ask us to track — logged here as an open item for the Tier-1 equivalence checks below rather
than something to silently paper over.

`Starting_Points.json` / `result_trace.json` both use `point_axes: ["z","y","x"]` float coordinates — consistent
ordering between seed input and traced output.

`run_parameters.json` and the `detail_parameters.ndjson` snapshots were generated on a Windows path
(`A:\20260817_demo_test_for_paper_v2\TubuleMAP\...`) with `use_GPU` true in `run_parameters.json` but the embedded
per-node `detail_parameters.ndjson` snapshots show `"use_GPU": false, "cuda_device": "cpu"` — i.e. the actual
recorded run that produced `expected_results/` executed on **CPU**, not GPU, despite the top-level config flag.
Worth noting for Phase A-C exit-gate criterion (d) (per-stage timing / hardware recording) and for anyone trying to
reproduce exact wall-clock timing against this reference.

## 4. Deterministic + tolerance-based equivalence metrics, 3-tier ladder, headless napari plan, open gaps

Captured directly in `TMAP_VALIDATION_PROTOCOL` (shared doc, attested update in the same change as this audit) —
not duplicated here. Summary of what's new there: concrete per-metric tolerances (counts, continuity/endpoints,
connectivity, lengths, branching/merge-split, geometry, cell-level assignment, segmentation overlap/topology,
units/spacing/orientation/labels/metadata preservation), the Tier 1/2/3 ladder scoped against the file structure
above, a headless napari (`QT_QPA_PLATFORM=offscreen` / `xvfb-run`) verification plan, and the explicit "needs
author agreement before claiming biological equivalence" gaps (data/model license+provenance from §1, and the
`mesh_mesh_mask.zarr` unit-metadata gap from §3).

## Not done in this pass

- No reach-out to the upstream author (David Brenes) — needs explicit Operator approval per R7.
- No migration of tracked binary assets to Git LFS/external storage — flagged as a separate, consciously-scoped
  follow-up, not bundled into this audit.
- `ortho_planes.hdf5` internal schema not yet dumped (group/dataset names, dtypes) — left for whoever builds the
  Tier-1 scoring script, since it needs `h5py` inspection rather than a license/structure audit.
