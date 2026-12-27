# aQuaDrip

**[中文](README.md) | English**

An intelligent drip irrigation design and fertigation analysis platform built on **QGIS + WNTR**.

aQuaDrip couples a GIS front end for network digitizing and agronomy-driven design with a
hydraulic simulation core ([wdrip-core](wdrip-core/)) that wraps WNTR/EPANET for drip-specific
modeling: per-emitter discharge laws, pressure-compensating (PC) and non-PC emitters in mixed
networks, valve-gated rotation shifts, and irrigation uniformity metrics.

## Features

- **Project management** — standard GeoPackage projects (fields / pipes / pumps / valves /
  nodes / observation points) with *Save As* that carries data, simulation history and the
  QGIS project file to a new location in one step.
- **Agronomy-driven design** — generate laterals from field polygons using planting pattern,
  row spacing and emitter spacing; place single laterals manually (segment-by-segment on
  interrupted fields) to reproduce as-built farm layouts.
- **Topology by geometry** — pipes are connected by geometric intersection with hierarchy
  rules (mainline → submain → lateral); crossing nodes, trimming and direction fixing are
  built in.
- **Hydraulic simulation** — three-tier engine strategy (EPANET toolkit → WNTR simulator →
  in-house fixed-point iterative solver) with automatic detection and fault fallback;
  pressure-dependent demand (PDD); emitter discharge q = k·P^x with per-node exponents;
  closed valves modeled with strict shutoff semantics; DEM-based elevations.
- **Irrigation quality metrics** — Christiansen's CU, distribution uniformity (DU) and
  the low-pressure quartile discharge ratio (LPQ). CU and DU follow ASAE EP405.1; LPQ
  is a pressure-ranked proxy, undefined when mean discharge is zero.
- **Model calibration** — observation-point based, hf²-weighted roughness adjustment with
  joint source-head calibration for supply-limited networks.
- **Management zones & rotation** — single-valve or multi-valve zones (manual custom labels
  or flow-based auto grouping); rotation scheduling simulates each valve group as one shift.
- **Zone planning (v0.3)** — plan rotation zones automatically from a priority raster / polygon
  layer (or a uniform field): domain segmentation, row-direction search, DP banding, per-zone
  inlet selection with a hybrid solver (a trained hydraulic surrogate for zones inside its
  training domain, the built-in exact zone solver for everything else), optional exact
  verification of every zone, and a tree
  mainline routed around zone submains / valves so no zone valve is bypassed. Writes zone
  polygons, row directions, inlets, gate valves, submains / risers and the mainline to the
  project layers; laterals are then generated per zone.
- **Zone hydraulic evaluation (v0.3)** — read-only exact solution (level field,
  Hazen-Williams) for selected polygons: minimum inlet head, flow cap and CU for every inlet
  candidate, compared with the source head; CSV export.
- **Results & export** — thematic visualization of any historical run; export node results
  (pressure + emitter flow) to GPKG / GeoJSON / Shapefile; pipe pressure-rating check;
  EPANET INP export.
- **Bilingual UI** — Simplified Chinese and English in a single package, following the QGIS
  language by default.

## Installation

### Requirements

| Dependency | Notes |
|---|---|
| QGIS ≥ 3.28 | LTR or newer |
| Python package `wntr` | hydraulic engine (QGIS ships numpy/pandas; only wntr needs to be installed) |

Zone Planning and Zone Hydraulic Evaluation only need the numpy / scipy bundled with QGIS
(a 0.5 MB surrogate model ships with the plugin).

### Option 1: Install from ZIP (recommended)

1. **Download** the latest `aquadrip-<version>.zip` from the GitHub *Releases* page
   (the ZIP bundles the `wdrip` core library and translation files — nothing else to fetch).
2. **Install**: QGIS menu `Plugins → Manage and Install Plugins → Install from ZIP`,
   pick the downloaded file → `Install Plugin`.
3. **Add the simulation dependency** — install wntr into the Python environment shipped
   with QGIS:

   | Platform | Command |
   |---|---|
   | macOS | `/Applications/QGIS.app/Contents/MacOS/bin/python3 -m pip install wntr` |
   | Windows (OSGeo4W Shell) | `python-o4w -m pip install wntr` |
   | Linux | `python3 -m pip install wntr --user` (use the interpreter QGIS runs on) |

4. **Enable** the plugin in the manager; the aQuaDrip toolbar appears when installed.

> Without wntr the plugin still loads, but simulation features will report the missing
> dependency.

### Option 2: From source (for development)

```bash
git clone https://github.com/Pepe-oss/aQuaDrip.git
```

Symlink the repository's `aquadrip-plugin` directory into the QGIS plugin folder
(the plugin auto-detects the sibling `wdrip-core`, and code changes take effect after
restarting QGIS):

| Platform | QGIS plugin directory (default profile) |
|---|---|
| macOS | `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins` |
| Windows | `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins` |
| Linux | `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins` |

```bash
# macOS example
ln -s "$(pwd)/aquadrip-plugin" \
  "$HOME/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/aquadrip"
```

Install wntr as in Option 1, step 3.

### Build a release ZIP

From the repository root (output goes to `dist/`):

```bash
python scripts/make_zip.py
```

## UI Language

The plugin ships with **Simplified Chinese** and **English** in a single package:

- Follows the QGIS UI language by default.
- Switch manually via `Plugins → aQuaDrip → 语言 Language`, then **restart QGIS**.

Translation sources live in `aquadrip-plugin/i18n/` (`.ts` sources, `.qm` compiled — both
are distributed). To update translations:

```bash
# 1. List strings missing a translation. The pylupdate bundled with QGIS only sees literal
#    QApplication.translate("Ctx", "…") calls, not the _tr("…") wrappers used by the modules;
#    this script catches both, and --insert appends the missing entries in the file's style.
python scripts/i18n_check.py --insert
# 2. Fill in the <translation> entries and drop type="unfinished"
# 3. Compile the .qm: lrelease if the Qt tools are installed, otherwise the pure-Python
#    compiler in this repo (same output format; --check reads every entry back)
python scripts/compile_qm.py aquadrip-plugin/i18n/aquadrip_en_US.ts --check
```

## Project Structure

```
aQuaDrip/
├── wdrip-core/          # Core Python library (usable standalone, without QGIS)
│   ├── wdrip/
│   │   ├── network/     # Data model (DripNetwork, emitters, links)
│   │   ├── topology/    # Topology engine
│   │   ├── builder/     # Network builders
│   │   ├── equipment/   # Equipment system
│   │   ├── simulation/  # WNTR simulation wrapper (3-tier engine strategy)
│   │   ├── analysis/    # Result analysis (CU/DU/LPQ, …)
│   │   ├── io/          # Import / export
│   │   ├── emitter_db/  # Emitter parameter database
│   │   ├── optimizer/   # Optimizer (V3+)
│   │   ├── settings/    # Configuration management
│   │   └── zoning/      # Zone planning core (solver, surrogate, planner, tree mainline, routing)
│   └── setup.py
├── aquadrip-plugin/     # QGIS plugin
├── docs/                # Documentation
├── scripts/             # Packaging / translation maintenance scripts
└── examples/            # Example data
```

## Status

- Version: 0.3.0 — core workflows (design → simulation → calibration → rotation) functional;
  adds **Zone Planning** (priority-driven rotation zones written to the project layers with
  gate valves and a tree mainline) and **Zone Hydraulic Evaluation** — see the
  [v0.3.0 release notes](docs/RELEASE_NOTES_v0.3.0.md).
- See `DEVELOPMENT_PLAN.md` for the roadmap.

## License

Released under the [MIT License](LICENSE).
