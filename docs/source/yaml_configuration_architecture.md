# Unified Compositional YAML Configuration Architecture (`pyhexwatershed` → `pyflowline` → `pyearthmesh`)

This document defines the 3-layer YAML configuration structure shared across **PyHexWatershed**, **PyFlowline**, and **PyEarthMesh**, matching the package and OOP boundaries (`hexwatershedcase` → `flowlinecase` → `MeshCase`).

---

## 1. Architecture & Data Flow

```mermaid
flowchart TD
    HW["pyhexwatershed_<region>.yaml\n(DEM, breach/elevation, hexwatershed binary, outputs)"]
    FL["pyflowline_<region>_<mesh>.yaml\n(river simplification, intersection, basins)"]
    BS["pyflowline_<region>_basins.yaml\n(outlets, flowline sources, thresholds)"]
    EM["pyearthmesh_<region>_<mesh>.yaml\n(mesh type, resolutions, bbox, boundary/coastline, JIGSAW)"]
    CPP["C++ hexwatershed binary\n(internal configuration.json +\n7-key configuration_basin.json)"]

    HW -- "paths.flowline" --> FL
    FL -- "paths.basins" --> BS
    FL -- "paths.mesh / paths.mesh_configuration" --> EM
    HW -. "_export_backend_json()" .-> CPP
```

### Design Principles
- **Standalone at every layer:** Each YAML runs directly in its own package (`pyearthmesh`, `pyflowline`, or `pyhexwatershed`) without duplication.
- **Single source of truth per concern:**
  - `pyearthmesh` owns mesh type, resolutions, bounding box, boundaries/coastlines, and JIGSAW tuning.
  - `pyflowline` owns river simplification, intersection, basin definitions (`basins.yaml`), and `DEFAULT_BASIN_CONFIG` / `pybasin`.
  - `pyhexwatershed` owns DEM/elevation processing, stream burning/breaching, watershed outputs, and C++ `hexwatershed` execution.
- **YAML-only user configs:** User-facing loaders, dumpers, and template generators accept only `.yaml` / `.yml` and raise `ValueError` for `.json` or other extensions.
- **Internal JSON boundary:** JSON is restricted strictly to the C++ `hexwatershed` binary IPC (`configuration.json` and `configuration_basin.json` via `_dump_backend_json`).

---

## 2. Layer-by-Layer Ownership

| Layer / File | Owns | Key Sections & Fields |
| :--- | :--- | :--- |
| **`pyhexwatershed_<region>.yaml`** | Watershed / flow-direction execution, DEM, C++ binary | `workflow` (`model`, `case_index`, `date`, `job`, `region`), `resolutions` (`breach_threshold`, `missing_value_dem`, `accumulation_threshold`), `flags` (`simulation`, `visualization`, `stream_burning_topology`, `save_elevation`, `elevation_profile`, `resample_method`, `force_watershed_boundary`, `endorheic_lake`, `user_provided_binary`, `slurm`), `paths` (`workspace_output`, `hexwatershed_bin`, `dem`, `flowline`). |
| **`pyflowline_<region>_<mesh>.yaml`** | River network & topology orchestration | `workflow` (`model`, `mesh_type`, `case_index`, `date`, `job`, `region`, `standalone`, `debug`), `resolutions` (`small_river_threshold`, `river_network_km`), `flags` (`simulation`, `visualization`, `simplification`, `create_mesh`, `enforce_min_edge_length`, `intersect`, `flowline`, `multiple_outlet`), `paths` (`workspace_input`, `workspace_output`, `basins`, `mesh` or `mesh_configuration`). |
| **`pyflowline_<region>_basins.yaml`** | Per-basin outlets, flowline datasets & thresholds (owned by `pyflowline`) | List of basins: `id`, `outlet` (`longitude`, `latitude`), `accumulation_threshold`, `small_river_threshold`, `breach_threshold` (optional), `flags` (`dam`, `debug`, `disconnected`, `endorheic`), `paths` (`dam`, `flowline_filter`, `flowline_raw`, `flowline_topo`, `watershed_boundary`). |
| **`pyearthmesh_<region>_<mesh>.yaml`** | Mesh generation, boundaries, coastline & backend tuning | `workflow` (`mesh_type`, `case_index`, `date`, `model`, `job`, `region`, `standalone`, `run_on_hpc`, `debug`), `resolutions` (`degree`, `meter`, `ocean_km`, `land_km`, `river_network_km`, `coastline_km`, `lake_boundary_km`, `watershed_boundary_km`), `region.bbox` (`left`, `right`, `bottom`, `top`), `flags` (`create_mesh`, `save_mesh`, `mesh_boundary`, `global`, `rotation`, `visualization`, `run_jigsaw`), `paths` (`workspace_input`, `workspace_output`, `mesh_boundary`, `spatial_reference`, `mesh_netcdf`, `river_network_*`, `lake_boundary_*`, `watershed_boundary_*`, `coastline_*`, `region_geometry`, `dam_vector`, `naturalearth_land`), `jigsaw`. |

---

## 3. Minimal Annotated YAML Templates

### 3.1 `pyhexwatershed_<region>.yaml`

```yaml
workflow:
  model: pyhexwatershed
  case_index: 1
  date: "20261224"
  job: hexwatershed
  region: mississippi

resolutions:
  breach_threshold: 10.0          # Depression breaching threshold (m)
  missing_value_dem: -9999.0      # DEM nodata sentinel

flags:
  simulation: true
  visualization: false
  stream_burning_topology: true
  save_elevation: true
  elevation_profile: true
  resample_method: 2
  force_watershed_boundary: true
  endorheic_lake: false
  user_provided_binary: true
  slurm: false

paths:
  workspace_output:
    Darwin: /Users/user/scratch/04model/pyhexwatershed/mississippi
    Linux: /data/share/user/04model/hexwatershed/mississippi
    default: ./output
  hexwatershed_bin:
    Darwin: /Users/user/workspace/cplus/hexwatershed/bin/hexwatershed
    Linux: /public/home/user/workspace/cplus/hexwatershed/bin/hexwatershed
    default: /usr/local/bin/hexwatershed
  dem: /path/to/dem.tif
  flowline: ../pyflowline/pyflowline_mississippi_mpas.yaml
```

### 3.2 `pyflowline_<region>_<mesh>.yaml`

```yaml
workflow:
  model: pyflowline
  mesh_type: mpas
  case_index: 1
  date: "20261224"
  job: mpas
  region: mississippi
  standalone: true
  debug: false

resolutions:
  small_river_threshold: 5000.0   # River reach pruning threshold (m)
  river_network_km: 5.0           # Min edge length at confluences (km)

flags:
  simulation: true
  visualization: false
  simplification: true
  create_mesh: true
  enforce_min_edge_length: true
  intersect: true
  flowline: true
  multiple_outlet: false

paths:
  workspace_input:
    Darwin: /Users/user/data/mississippi/input
    Linux: /public/home/user/data/mississippi/input
    default: ./input
  workspace_output:
    Darwin: /Users/user/scratch/04model/pyflowline/mississippi
    Linux: /data/share/user/04model/pyflowline/mississippi
    default: ./output
  basins: ./pyflowline_mississippi_basins.yaml
  mesh_configuration: ../pyearthmesh/pyearthmesh_mississippi_mesh.yaml
```

### 3.3 `pyflowline_<region>_basins.yaml`

```yaml
- id: 1
  outlet:
    longitude: -89.25
    latitude: 29.15
  accumulation_threshold: 100000.0
  small_river_threshold: 5000.0
  flags:
    dam: false
    debug: false
    disconnected: false
    endorheic: false
  paths:
    dam: ""
    flowline_filter: ./input/river/rivers_simplified.geojson
    flowline_raw: ./input/river/rivers_simplified.geojson
    flowline_topo: ""
    watershed_boundary: ./input/watershed_boundary/watershed_boundary.geojson
```

### 3.4 `pyearthmesh_<region>_<mesh>.yaml`

```yaml
workflow:
  mesh_type: mpas
  case_index: 1
  date: "20261224"
  model: jigsaw
  job: mpas
  region: mississippi
  standalone: true
  run_on_hpc: false
  debug: false

resolutions:
  degree: 0.05
  meter: 5000.0
  ocean_km: 100.0
  land_km: 50.0
  river_network_km: 5.0
  coastline_km: 10.0
  lake_boundary_km: 5.0
  watershed_boundary_km: 5.0

region:
  bbox:
    left: -113.9333
    right: -77.8417
    bottom: 29.0873
    top: 50.6421

flags:
  create_mesh: true
  save_mesh: true
  mesh_boundary: true
  global: false
  rotation: false
  visualization: false
  run_jigsaw: true

paths:
  workspace_input: ./input
  workspace_output: ./output
  mesh_boundary: ./input/watershed_boundary/watershed_boundary.geojson
  spatial_reference: ./input/watershed_boundary/watershed_boundary.geojson
  river_network_vector: ./input/river/rivers_simplified.geojson
  river_network_raster: ./input/river/river_network_mask.tif
  watershed_boundary_vector: ./input/watershed_boundary/watershed_boundary.geojson
  watershed_boundary_raster: ./input/watershed_boundary/watershed_boundary_mask.tif
  coastline_vector: ./input/coastline/land_ocean_mask.geojson
  coastline_raster: ./input/coastline/land_ocean_mask.tif
  region_geometry: ./input/region.geojson
  naturalearth_land: ./input/naturalearth_land.geojson

jigsaw:
  standalone: true
  dhdx_lim: 0.12
  optm_iter: 64
  hfun_hmin: 2.0
  iFlag_geom: true
  iFlag_spac: true
  iFlag_geom_river_network: true
  iFlag_spac_river_network: true
  iFlag_spac_watershed_boundary: true
  iFlag_spac_coastline: true
```

---

## 4. Path Resolution, Composition & Override Rules

### 4.1 Path Resolution (All Layers)
- **Platform mapping:** Any path entry may be a string or a `{Darwin, Linux, Windows, default}` mapping selected via `platform.system()`.
- **Env vars & `~`:** `$VAR` (`os.path.expandvars`) and `~` (`Path.expanduser()`) are expanded before resolution.
- **Relative paths:** Resolved relative to the **YAML file's parent directory** (never the current working directory).

### 4.2 `pyhexwatershed` → `pyflowline` Composition
In `pyhexwatershed/config/config_manager.py`:
1. Resolves `paths.flowline` (or `paths.flowline_configuration`) relative to the `pyhexwatershed` YAML and enforces `.yaml` / `.yml`.
2. Loads the child via `pyflowline.config.config_manager.load_workflow_config(...)` (which transitively loads `paths.basins` and `paths.mesh` / `paths.mesh_configuration`).
3. **Keys kept by `pyhexwatershed` (never overwritten by child):**
   `sModel`, `iCase_index`, `sDate`, `sJob`, `sRegion`, `sWorkspace_output`, `sFilename_model_configuration`, `config_file`, `sFilename_hexwatershed`, `sFilename_hexwatershed_bin`, `sFilename_dem`.
4. **Runtime delegation on `hexwatershedcase`:**
   - `flowlinecase` receives the `pyflowline`-loaded config directly with runtime overrides `iFlag_standalone_in=0`, `sModel_in="pyflowline"`, and `sWorkspace_output_in=oPyhexwatershed.sWorkspace_output_pyflowline`.
   - `hexwatershedcase` delegates `sMesh_type`, `dResolution_meter`, and `sFilename_mesh` via read-only `@property` accessors backed by `self.pPyFlowline` / `pMesh_case`.
   - `hexwatershedcase` reuses `oPyflowline.aBasin` rather than duplicating `DEFAULT_BASIN_CONFIG`.

### 4.3 `pyflowline` → `pyearthmesh` Composition
In `pyflowline/config/config_manager.py` and `pyflowline/classes/pycase.py`:
1. Resolves `paths.mesh` (or `paths.mesh_configuration`) relative to the `pyflowline` YAML and enforces `.yaml` / `.yml`.
2. Loads via `pyearthmesh.config.config_manager.load_workflow_config(...)` so mesh-relative paths resolve against the `pyearthmesh` YAML directory.
3. Compiles with `pyearthmesh`'s `compile_workflow(...)` for registered mesh workflows (`mpas`, `latlon`, `healpix`, `rhealpix`, `isea`), preserving `jigsaw:` (plus `dResolution_*`) under `compiled["aConfig_jigsaw"]`. Falls back to `pyflowline`'s `compile_workflow(...)` for other mesh types (`hexagon`, `square`, `dggrid`, `tin`).
4. When `flowlinecase` constructs `MeshCase(mesh_config)`, shared runtime fields (`iFlag_standalone`, `sJob`, `sRegion`, `sWorkspace_output`, `iMesh_type`, `sMesh_type`) are overridden in memory without mutating `mesh.yaml` on disk.

> **Note on `standalone`:** `workflow.standalone: true` inside `pyearthmesh_<region>_<mesh>.yaml` describes standalone `pyearthmesh` execution. When invoked by `pyflowline` (or transitively by `pyhexwatershed`), `iFlag_standalone` is overridden at runtime (`1` for standalone `pyflowline`, `0` inside `pyhexwatershed`).

### 4.4 YAML-Only Policy & Internal C++ JSON Boundary
All user-facing configuration files use `.yaml` / `.yml` only (`_parse_config_file`, `_dump_config_file`, `dump_workflow_config`, and `create_configuration` raise `ValueError` for `.json` or other extensions). Legacy `pyhexwatershed.configuration` shims, `change_*_key_value` disk-mutating helpers, `path_manager`, `create_model_configuration`, and `*_export_config_to_json` / `*_export_config_to_yaml` wrappers have been removed in favor of in-memory `load_configuration(path, **kwargs)` overrides and `case.export_config()`.

JSON is restricted strictly to internal C++ IPC and runtime data artifacts:
1. **`configuration.json`** — written automatically by `hexwatershedcase._export_backend_json()` (invoked by `export_config()` and `pyhexwatershed_generate_bash_script()`) containing watershed/DEM parameters, `sMesh_type`, and `sFilename_basins` pointing to `configuration_basin.json`.
2. **`configuration_basin.json`** — serialized directly from `self.pPyFlowline.aBasin` (decoupled from `pyflowline`'s YAML-only config) and projected strictly to the **7 keys** read by C++ `src/json/basin.cpp`:
   `lBasinID`, `dLongitude_outlet_degree`, `dLatitude_outlet_degree`, `dAccumulation_threshold`, `dBreach_threshold`, `lCellID_outlet`, `iFlag_endorheic`.
3. **Runtime model data exchange files** — `mesh_info.json`, `flowline_info.json`, `hexwatershed.json`, `watershed.json`, `stream_edge.json`, `animation.json`, and `tojson()`.

---

## 5. Concrete Multi-Layer Layout (Mississippi)

```text
codes/mississippi/
├── pyhexwatershed/
│   ├── pyhexwatershed_mississippi_mpas.yaml   # paths.flowline -> ../pyflowline/pyflowline_mississippi_mpas.yaml
│   └── pyhexwatershed_workflow.py
├── pyflowline/
│   ├── pyflowline_mississippi_mpas.yaml       # paths.basins + paths.mesh_configuration
│   ├── pyflowline_mississippi_basins.yaml     # basin outlet & river paths
│   └── run_pyflowline_mpas.py
└── pyearthmesh/
    └── pyearthmesh_mississippi_mesh.yaml      # MPAS mesh, boundaries, coastline, JIGSAW
```

---

## 6. Canonical 9-Function Config API (All Packages)

Each package (`pyhexwatershed`, `pyflowline`, `pyearthmesh`) exposes the same canonical API on both `<pkg>` and `<pkg>.config`:

| Function | Responsibility |
| :--- | :--- |
| `create_configuration(filename, ...)` | Generate a `.yaml` template (rejects non-YAML extensions). |
| `load_configuration(filename, **kwargs)` | Load `.yaml`, apply in-memory overrides, return instantiated case object. |
| `create_workflow(config_or_path, **kwargs)` | Build and return case/workflow object from path, `WorkflowSpec`, or `dict`. |
| `load_workflow_config(filename)` | Load `.yaml`, resolve OS/env/relative paths & child configs, return compiled `dict`. |
| `dump_workflow_config(config, filename)` | Clean `Path`/NumPy values and write `.yaml` (rejects non-YAML extensions). |
| `compile_workflow(spec_or_config)` | Compile sectioned YAML or `WorkflowSpec` into backend-native keys. |
| `package_root()` | Locate installed `<pkg>` directory. |
| `project_root()` | Locate repository root (`setup.py` / `pyproject.toml`). |
| `join_project_path(*args)` | Join path components relative to `project_root()`. |

---

## 7. Related Documentation
- [PyFlowline Architecture Reference](../../../pyflowline/docs/source/architecture.md)
- [PyFlowline–PyEarthMesh Split Design](../../../pyflowline/plans/pyflowline_pyearthmesh_split_design.md)
- [PyEarthMesh Architecture Reference](../../../pyearthmesh/docs/source/architecture.md)
