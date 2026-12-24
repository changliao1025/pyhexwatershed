# Compositional YAML Configuration Architecture (`pyhexwatershed` → `pyflowline` → `pyearthmesh`)

This document describes the 3-layer YAML configuration split across **PyHexWatershed**, **PyFlowline**, and **PyEarthMesh**, matching the package and OOP boundaries (`pyhexwatershedcase` → `flowlinecase` → `MeshCase`).

---

## 1. Overview Hierarchy

```mermaid
flowchart TD
    HW["pyhexwatershed_<region>.yaml\n(DEM, breach/elevation, hexwatershed binary, outputs)"]
    FL["pyflowline_<region>_<mesh>.yaml\n(river simplification, intersection, basins)"]
    BS["pyflowline_<region>_basins.yaml\n(outlet coordinates, flowline sources, pruning thresholds)"]
    EM["pyearthmesh_<region>_<mesh>.yaml\n(mesh type, resolutions, bbox, boundary/coastline, JIGSAW)"]

    HW -- "paths.flowline" --> FL
    FL -- "paths.basins" --> BS
    FL -- "paths.mesh" --> EM
```

Each child YAML is **standalone-runnable** in its own package:
- `pyearthmesh_<region>_<mesh>.yaml` runs directly in `pyearthmesh`.
- `pyflowline_<region>_<mesh>.yaml` runs directly in `pyflowline` (loading `paths.basins` and `paths.mesh`).
- `pyhexwatershed_<region>.yaml` runs directly in `pyhexwatershed` (transitively loading `paths.flowline` → `paths.basins` & `paths.mesh`).

---

## 2. Responsibility Split

| Layer / File | Owns | Examples |
| :--- | :--- | :--- |
| **`pyhexwatershed_<region>.yaml`** | Watershed / flow-direction settings & execution | `workflow` (`model`, `case_index`, `date`, `job`, `region`), `resolutions` (`breach_threshold`, `missing_value_dem`), `flags` (`simulation`, `visualization`, `use_mesh_dem`, `stream_burning_topology`, `save_elevation`, `elevation_profile`, `resample_method`, `force_watershed_boundary`, `endorheic_lake`, `user_provided_binary`), `paths` (`workspace_output`, `hexwatershed_bin`, `dem`, `flowline`). |
| **`pyflowline_<region>_<mesh>.yaml`** | River network & topology orchestration | `workflow`, `resolutions` (`accumulation_threshold`, `small_river_threshold`, `river_network_km`), `flags` (`simplification`, `enforce_min_edge_length`, `intersect`, `flowline`, `multiple_outlet`), `paths` (`workspace_input`, `workspace_output`, `basins`, `mesh`). |
| **`pyflowline_<region>_basins.yaml`** | Per-basin outlets & flowline datasets | `id`, `outlet` (`longitude`, `latitude`), `accumulation_threshold`, `small_river_threshold`, `flags` (`dam`, `debug`, `disconnected`), `paths` (`dam`, `flowline_filter`, `flowline_raw`, `flowline_topo`). |
| **`pyearthmesh_<region>_<mesh>.yaml`** | Mesh generation, boundaries, coastline & backend tuning | `workflow` (`mesh_type`, `case_index`, `date`, `job`, `region`, `standalone`, `debug`), `resolutions` (`degree`, `meter`, `ocean_km`, `land_km`, `river_network_km`, `coastline_km`, `lake_boundary_km`, `watershed_boundary_km`), `region.bbox`, `flags` (`create_mesh`, `save_mesh`, `mesh_boundary`, `rotation`, `global`, `run_jigsaw`), `paths` (`mesh_boundary`, `mesh_netcdf`, `spatial_reference`, `river_network_*`, `coastline_*`, `watershed_boundary_*`, `region_geometry`, `naturalearth_land`), `jigsaw`. |

---

## 3. Resolution & Override Rules

### `pyhexwatershed` loading `paths.flowline`
Implemented in [`pyhexwatershed/config/config_manager.py`](../pyhexwatershed/config/config_manager.py) (`load_workflow_config`):
1. Resolves `paths.flowline` (or `paths.flowline_configuration`) relative to the `pyhexwatershed` YAML and validates `.yaml` / `.yml`.
2. Loads the child file via `pyflowline.config.config_manager.load_workflow_config(...)`, which transitively resolves `paths.basins` and `paths.mesh` relative to the `pyflowline` YAML.
3. **Keys kept by `pyhexwatershed` (never overwritten by child config):**
   `sModel`, `iCase_index`, `sDate`, `sJob`, `sRegion`, `sWorkspace_output`, `sFilename_model_configuration`, `config_file`, `sFilename_hexwatershed`, `sFilename_hexwatershed_bin`, `sFilename_dem`.
4. **Keys merged from `pyflowline`:**
   - `mesh_config` is forwarded directly.
   - Any unset/empty keys in `pyhexwatershed` are populated from `pyflowline`.
   - `sMesh_type`, `dResolution_meter`, `nOutlet`, and `iFlag_multiple_outlet` are inherited if not explicitly set in the `pyhexwatershed` YAML.

### `pyflowline` loading `paths.mesh`
Implemented in [`pyflowline/config/config_manager.py`](../../pyflowline/pyflowline/config/config_manager.py) (`load_workflow_config`, `_compile_mesh_section`) and [`pycase.py`](../../pyflowline/pyflowline/classes/pycase.py):
1. Resolves `paths.mesh` (or `paths.mesh_configuration`) relative to the `pyflowline` YAML and validates `.yaml` / `.yml`.
2. Loads via `pyearthmesh.config.config_manager.load_workflow_config(...)` so relative paths inside `mesh.yaml` resolve relative to `mesh.yaml`'s directory.
3. Compiles with `pyearthmesh`'s `compile_workflow(...)` for registered mesh workflows (`mpas`, `latlon`, `healpix`, `rhealpix`, `isea`), preserving `jigsaw:` (plus `dResolution_*`) under `compiled["aConfig_jigsaw"]`. Falls back to `pyflowline`'s `compile_workflow(...)` for other mesh types (`hexagon`, `square`, `dggrid`, `tin`).
4. When `flowlinecase` constructs `MeshCase(mesh_config)`, it overrides runtime-shared fields (`iFlag_standalone`, `sJob`, `sRegion`, `sWorkspace_output`, `iMesh_type`, `sMesh_type`) in memory without modifying `mesh.yaml` on disk.

> **Note on `standalone`:** `workflow.standalone: true` inside `pyearthmesh_<region>_<mesh>.yaml` describes standalone `pyearthmesh` execution. When invoked by `pyflowline` (or transitively by `pyhexwatershed`), `iFlag_standalone` is overridden at runtime to match the parent workflow (`1` for standalone `pyflowline`, `0` when called inside `pyhexwatershed`).

---

## 4. Concrete Example (Mississippi)

```text
codes/mississippi/
├── pyhexwatershed/
│   ├── pyhexwatershed_mississippi_mpas.yaml   # paths.flowline -> ../pyflowline/pyflowline_mississippi_mpas.yaml
│   └── pyhexwatershed_workflow.py
└── pyflowline/
    ├── pyflowline_mississippi_mpas.yaml       # paths.basins + paths.mesh
    ├── pyflowline_mississippi_basins.yaml     # basin outlet & river paths
    ├── pyearthmesh_mississippi_mesh.yaml      # MPAS mesh, boundaries, coastline, JIGSAW
    └── run_pyflowline_mpas.py
```

---

## 5. Related Documentation
- [yaml_only_configuration_migration.md](yaml_only_configuration_migration.md) — YAML-only configuration rules in `pyhexwatershed`.
- [PyFlowline Architecture Reference](../../pyflowline/docs/source/architecture.md)
- [PyFlowline–PyEarthMesh Split Design](../../pyflowline/plans/pyflowline_pyearthmesh_split_design.md)
- [PyEarthMesh Architecture Reference](../../pyearthmesh/docs/source/architecture.md)
