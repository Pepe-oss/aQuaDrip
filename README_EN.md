# aQuaDrip

**[中文](README.md) | English**

An intelligent drip irrigation design and fertigation analysis platform built on **QGIS + WNTR**.

aQuaDrip couples a GIS front end for network digitizing and agronomy-driven design with a
hydraulic simulation core ([wdrip-core](wdrip-core/)) that wraps WNTR/EPANET for drip-specific
modeling: per-emitter discharge laws, pressure-compensating (PC) and non-PC emitters in mixed
networks, valve-gated rotation shifts, and irrigation uniformity metrics. The core does not
depend on QGIS and can be used standalone.

## Features

- **Project management** — standard GeoPackage projects (fields / pipes / pumps / valves /
  nodes / zones / observation points) with *Save As* that carries data, simulation history and the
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
  inlet selection, and a tree mainline routed around zone submains / valves so no zone valve is
  bypassed. Writes zone polygons, row directions, inlets, gate valves, submains / risers and the
  mainline to the project layers; laterals are then generated per zone.
  See [Zone planning](#zone-planning).
- **Zone hydraulic evaluation (v0.3)** — read-only exact solution (level field,
  Hazen-Williams) for selected polygons: minimum inlet head, flow cap and CU for every inlet
  candidate, compared with the source head; CSV export.
- **Results & export** — thematic visualization of any historical run; export node results
  (pressure + emitter flow) to GPKG / GeoJSON / Shapefile; pipe pressure-rating check;
  EPANET INP export.
- **Bilingual UI** — Simplified Chinese and English in a single package, following the QGIS
  language by default.

## Quick start

All tools sit on the aQuaDrip toolbar at the top; the side panel has **Log / Calibration /
Rotation** tabs. A typical workflow:

| Step | Tool | What it does |
|---|---|---|
| 1 | Create Layers | New project: name and folder (optional orthophoto and DEM) → standard GeoPackage layers plus a `.qgz` project. Use *Open Project* for an existing one |
| 2 | Edit Properties | Digitize fields (`aqd_fields`), the source node (`aqd_nodes`), pipes (`aqd_pipes`), valves and pumps in QGIS, then select features to edit their parameters |
| 3 | Generate Laterals | Select fields → planting pattern, ridge spacing, tapes per ridge, emitter spacing → *Save & Generate Laterals*; use *Place Laterals Manually* on interrupted fields |
| 4 | Generate Crossing Nodes | Select a pipe; a junction is created wherever it crosses a pipe of another type |
| 5 | Run Simulation | Pick a precision (fast / standard / high / custom) → sync layers, build the network, run WNTR, write results back; *Visualize* shows pressure and flow |
| 6 | Start Calibration | The **Calibration** tab compares measured and simulated values at observation points; *Start Calibration* adjusts pipe roughness (optionally the source head too), then apply the result |
| 7 | Zone Division / Zone Planning | Valves already placed: one zone per valve, or group valves by flow. Starting from scratch: plan zones from a priority map (next section) |
| 8 | Rotation Management | Set the irrigation depth per zone and the order → *Run Rotation Simulation*; each zone reports CU, DU, mean and max pressure and the required duration |
| — | Trim Pipe / Pressure Check / Export INP | Used as needed |

> *Run Simulation* and *Rotation Management* need wntr. Without it the plugin still loads and
> these features report the missing dependency.

## Zone planning

The input is a field and a map of "what matters most"; the output is a set of rotation zones
ready to be written to the project: each zone's boundary, lateral direction, inlet, submain and
zone valve, plus a tree mainline tying them together. The core is ported from LateralML, a
research tool: priority components → domains → row-direction search → DP banding →
equal-area sections → minimum inlet head for every inlet candidate of every zone → scoring on
(infeasible zones, impurity, zone count, cost, required head).

### Steps

1. **Prepare the priority layer**: a raster (e.g. crop / soil / irrigation priority classes) or a
   polygon layer with an integer field. Choose *none* to treat the whole field as one class.
2. **Open *Zone Planning***: pick the field, the priority layer and the analysis resolution
   (default 2 m; with a raster, use its native cell size) and the source; check the source head
   and design flow.
3. **Drip specifications**: lateral and emitter spacing, emitter coefficient k and exponent x, lateral
   diameter, Hazen-Williams C, submain diameter, minimum emitter pressure.
4. **Planning conditions**: four switches (*Domain per priority
   connected component*, *Absorb fragments into the nearest domain*, *Choose row direction per
   domain*, *Minimize zone count*), the area cap (*Automatic from design flow* available), the
   row-direction step, the solver (below), *Exact verification of each zone after planning*,
   and the mainline mode (*Tree mainline (lowest cost)*, greedy diameters, or no mainline).
5. ***Run Planning***: runs in the background and can be cancelled. The summary reports domains, zones,
   coverage, required source head, cost and how the mainline was routed (detours; edges that
   could not be routed and need a manual connection). The table lists every zone with its inlet,
   minimum inlet head, CU and flow.
6. ***Write to Project Layers***: zone polygons (`aqd_zones`), inlet nodes, zone gate valves,
   submains / risers and the tree mainline. By default the previous plan is replaced; appending
   with new numbers is also available.
7. **Laterals**: select zones in the table → *Generate Laterals for Selected Zones*, then
   continue with *Generate Crossing Nodes → Run Simulation / Rotation Management*. Hydraulically, water can only
   enter a zone through its valve, so closing the valve isolates the zone.

### Solvers

Planning needs, for every inlet candidate of every zone, the minimum inlet head at which the
worst emitter reaches the required pressure. Three solvers are available:

| Option | How it computes | When to use |
|---|---|---|
| Hybrid (default) | Surrogate model for zones inside its validity range, zone solver for the rest | Almost always |
| Surrogate model | Surrogate model everywhere | Matching the paper; verify afterwards |
| Zone solver | Exact zone solver everywhere | No surrogate needed; slowest, most general |

- **Surrogate model**: a small network maps 39 shape / spec features straight to the minimum
  inlet head. It is fast but only reliable inside its training range. Specifications must
  satisfy: lateral spacing = emitter spacing ∈ {0.25, 0.30, 0.40} m, emitters 1.4–3.2 L/h,
  exponent x of 0.5 or 0.15, laterals Φ16 / 20, submains Φ63–110, Hazen-Williams C 120–150,
  level field; the zone area must be between 0.13 and 0.80 ha. Outside the spec range the whole
  plan switches to the zone solver and the dialog says so.
- **Zone solver**: segment-by-segment hydraulic solution of the submain and every lateral
  (level field, Hazen-Williams). It agrees with the simulation engine on the same layout and
  handles any specification.
- **Exact verification after planning**: re-solves the zones the surrogate planned with the
  zone solver and computes each zone's CU and flow. On by default.

Typical timings (QGIS's bundled Python, the paper field: 52 ha, 116 zones): hybrid planning
about 15 s plus 17 s verification; surrogate model only about 8 s; zone solver only about
3.5 minutes. Time scales with the number of zones.

### Scope and limitations

- Zone planning and zone hydraulic evaluation assume a level field; networks that need
  elevations go through *Run Simulation*.
- Small fields may not yield feasible zones under the default band height (40–84 m) and zone
  width (50–170 m), giving a low coverage — lower the area cap or the row-direction step.
- Priority maps (kriging / clustering) are prepared outside the plugin and read as a raster or
  polygons.
- A zone whose valve upstream point is boxed in by neighbouring submains cannot be connected to
  the mainline; the summary gives the count and it needs a manual connection.
- Laterals are generated per zone, not for the whole field at once (topology building is a
  pairwise intersection and would be slow in one pass).

## Zone hydraulic evaluation

Select polygons on the map (fields, zones or any polygon layer), open *Zone Hydraulic
Evaluation* — the spec is pre-filled from the selected field — and press *Run Evaluation*. The table has
one row per polygon: area, emitter count, coverage, best inlet, minimum inlet head, flow-cap
head, flow, CU and whether the source head suffices; below it, the per-inlet details of the
selected polygon. It is read-only and never changes project data; results can be saved as CSV
and shown on the map.

## Installation

### Requirements

| Dependency | Notes |
|---|---|
| QGIS ≥ 3.28 | LTR or newer |
| Python package `wntr` | hydraulic engine (QGIS ships numpy/pandas; only wntr needs to be installed) |

Zone Planning and Zone Hydraulic Evaluation only need the numpy / scipy bundled with QGIS. A
0.5 MB surrogate model ships with the plugin and, in the default hybrid mode, is used only where
it is reliable (in-range specifications and zone areas); every other zone is solved by the
built-in exact zone solver.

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

## Development

```bash
# Core unit tests (inside wdrip-core, any Python with numpy / scipy)
cd wdrip-core
python -m pytest tests -q
WDRIP_SLOW_TESTS=1 python -m pytest tests -q              # plus the full exact verification of both paper cases

# Plugin headless tests (no QGIS GUI; the Python bundled with QGIS is picked up automatically)
bash aquadrip-plugin/tests/run_all.sh
WDRIP_SLOW_TESTS=1 bash aquadrip-plugin/tests/run_all.sh  # plus the paper field end to end (116 zones)
```

Simulation tests need an interpreter with WNTR. When the Python bundled with QGIS lacks it, the
plugin tests look for one on the PATH and skip otherwise. What each test covers is listed in
[`aquadrip-plugin/tests/README.md`](aquadrip-plugin/tests/README.md).

### Agent skill

The repository ships a ZCode skill, [`aquadrip-design`](.agents/skills/aquadrip-design/SKILL.md): it lets an AI assistant guide the drip-irrigation design workflow and run zone-planning trials and zone hydraulic evaluation outside QGIS by calling `wdrip.zoning` directly (no QGIS needed, only numpy / scipy / shapely). Install it into the user-level skill directory so it works from any workspace:

```bash
bash .agents/skills/aquadrip-design/scripts/install.sh      # symlink into ~/.agents/skills/ by default
.agents/skills/aquadrip-design/scripts/aqd selftest          # reproduces the paper baseline (9 domains / 116 zones)
```

## Status

- Version: 0.3.0 — core workflows (design → simulation → calibration → rotation) functional;
  adds **Zone Planning** (priority-driven rotation zones written to the project layers with
  gate valves and a tree mainline) and **Zone Hydraulic Evaluation** — see the
  [v0.3.0 release notes](docs/RELEASE_NOTES_v0.3.0.md).
- See `DEVELOPMENT_PLAN.md` for the roadmap.

## License

Released under the [MIT License](LICENSE).
