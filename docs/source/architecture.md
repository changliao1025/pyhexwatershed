# PyHexWatershed Architecture Reference

`pyhexwatershed` is a mesh-independent watershed delineation and flow-direction modeling framework developed by Dr. Chang Liao (Pacific Northwest National Laboratory / E3SM project).

It is the top-level hydrologic workflow layer of the **PyEarthSuite** ecosystem: it delegates conceptual river-network simplification, basin definitions, and flowline–mesh topology reconstruction to `pyflowline` (via `flowlinecase`), which in turn delegates mesh generation and boundary/coastline preprocessing to `pyearthmesh` (via `MeshCase`). `pyhexwatershed` then assigns DEM elevations to mesh cells, orchestrates the C++ `hexwatershed` depression-breaching and flow-direction solver, and analyzes/exports watershed outputs.

---

## 1. Architectural Philosophy & Design Principles

PyHexWatershed is built around four core design principles:

1. **Clear 3-Layer Package Boundaries (Watershed vs. River Network vs. Mesh)**:
   - **`pyhexwatershed`** owns DEM resampling and elevation assignment, elevation profile computation, depression breaching / stream-burning parameters, C++ `hexwatershed` binary execution, and watershed analysis/export/visualization.
   - **`pyflowline`** owns basin definitions (`basins.yaml`, `DEFAULT_BASIN_CONFIG`, `pybasin`), river simplification, flowline–mesh intersection, and conceptual topology reconstruction.
   - **`pyearthmesh`** owns mesh configuration defaults (`DEFAULT_MESH_CONFIG`), mesh type, resolutions, bounding box, boundary/coastline preprocessing, and JIGSAW/DGGRID mesh generation.

2. **OOP Composition & Property Delegation**:
   - `hexwatershedcase` holds a single `self.pPyFlowline` (`flowlinecase`) instance rather than duplicating mesh or river-simplification attributes.
   - Shared mesh metadata (`sMesh_type`, `dResolution_meter`, `sFilename_mesh`) is exposed via read-only `@property` accessors delegating to `self.pPyFlowline` / `pMesh_case`.
   - `hexwatershedcase` reuses `oPyflowline.aBasin` and imports `DEFAULT_BASIN_CONFIG` from `pyflowline.config.config_manager`.

3. **Zero-Alias Compositional YAML-Only Configuration**:
   - User-facing configuration uses `.yaml` / `.yml` exclusively via `pyhexwatershed.config` (canonical 9-function API).
   - `paths.flowline` composes a standalone `pyflowline` YAML (which transitively composes `paths.basins` and `paths.mesh` / `paths.mesh_configuration`).
   - Runtime overrides are passed in memory to `load_configuration(path, **kwargs)` rather than mutating files on disk.

4. **Strict Internal JSON Boundary for the C++ Binary**:
   - JSON serialization is isolated inside `_dump_backend_json()` / `_export_backend_json()`.
   - `configuration.json` carries runtime watershed/DEM parameters and `sMesh_type`.
   - `configuration_basin.json` is projected strictly to the **7 keys** read by C++ `src/json/basin.cpp` (`lBasinID`, `dLongitude_outlet_degree`, `dLatitude_outlet_degree`, `dAccumulation_threshold`, `dBreach_threshold`, `lCellID_outlet`, `iFlag_endorheic`).

---

## 2. High-Level System Architecture

```mermaid
flowchart TD
    subgraph Frontend ["Configuration & Orchestration"]
        YAML["pyhexwatershed_<region>.yaml\n(paths.flowline -> pyflowline YAML)"]
        User["User Script / HPC Runner"]
    end

    subgraph Config ["pyhexwatershed.config"]
        CM["config_manager.py\n(YAML-only, compile_workflow,\nload_configuration, create_workflow)"]
    end

    subgraph Core ["pyhexwatershed.classes"]
        Case["hexwatershedcase (pycase.py)"]
        Helpers["_hpc.py, _visual.py"]
    end

    subgraph Algo ["pyhexwatershed.algorithms.auxiliary"]
        Aux["export_json_to_geojson_polygon/polyline,\nmerge_cell_to_polygon,\nmerge_stream_edge_to_stream_segment"]
    end

    subgraph Upstream ["PyFlowline & PyEarthMesh"]
        FL["flowlinecase & pybasin\n(pyflowline)"]
        MC["MeshCase & workflows\n(pyearthmesh)"]
    end

    subgraph Backend ["C++ Solver Boundary"]
        JSON["configuration.json +\n7-key configuration_basin.json"]
        CPP["hexwatershed C++ binary"]
    end

    YAML --> CM
    User --> CM
    CM --> Case
    Case --> Helpers
    Case --> FL
    FL --> MC
    Case --> JSON
    JSON --> CPP
    CPP --> Case
    Case --> Aux
```

---

## 3. Subsystem Breakdown

### 3.1 `pyhexwatershed.config`
YAML-only configuration management, compositional loading, compilation, and case factory.

| Module | Key Functions & Constants | Description |
| :--- | :--- | :--- |
| [`config_manager.py`](../../pyhexwatershed/config/config_manager.py) | `DEFAULT_HEXWATERSHED_CONFIG`, `DEFAULT_BASIN_CONFIG` (imported from `pyflowline`), `WorkflowSpec`, `HexwatershedConfigManager`, `BasinConfigManager`, `create_configuration()`, `create_basin_configuration()`, `load_configuration()`, `create_workflow()`, `load_workflow_config()`, `dump_workflow_config()`, `compile_workflow()`, `package_root()`, `project_root()`, `join_project_path()` | Canonical 9-function API. Composes `paths.flowline` via `pyflowline.config.config_manager.load_workflow_config`, resolves `$VAR`/`~`/relative/platform paths, and wires `hexwatershedcase` + `flowlinecase` in `_instantiate_workflow()`. |

### 3.2 `pyhexwatershed.classes`
Case lifecycle orchestration, DEM elevation assignment, C++ backend execution, visualization, and HPC job generation.

| Module / Class | Key Responsibilities | Description |
| :--- | :--- | :--- |
| [`pycase.py`](../../pyhexwatershed/classes/pycase.py) (`hexwatershedcase`) | `setup()`, `run_pyflowline()`, `assign_elevation_to_cells()`, `update_outlet()`, `export_config()`, `_export_backend_json()`, `run_hexwatershed()`, `analyze()`, `export()`, `evaluate()`, `postrun()` | Top-level watershed case controller. Delegates `sMesh_type`, `dResolution_meter`, and `sFilename_mesh` via `@property` to `self.pPyFlowline`; manages DEM resampling, C++ binary invocation, and GeoJSON/GeoParquet output export. |
| [`_hpc.py`](../../pyhexwatershed/classes/_hpc.py) | `_pyhexwatershed_create_hpc_job()`, `_pyhexwatershed_submit_hpc_job()` | Generates `run_pyhexwatershed.py` and SLURM batch scripts (`submit.job`) calling `load_configuration()` and `export_config()`. |
| [`_visual.py`](../../pyhexwatershed/classes/_visual.py) | `plot()`, `_animate()` | Case-level variable maps (elevation, slope, drainage area, flow direction, distance to outlet, polygons/polylines) and animations. |

### 3.3 `pyhexwatershed.algorithms.auxiliary`
Post-processing and vector export helpers converting C++ JSON outputs into GIS formats:

| Module | Description |
| :--- | :--- |
| `export_json_to_geojson_polygon.py` | Serial/parallel conversion of watershed cell JSON outputs to polygon GeoJSON. |
| `export_json_to_geojson_polyline.py` | Serial/parallel conversion of flow-direction / stream JSON outputs to polyline GeoJSON. |
| `merge_cell_to_polygon.py` | Dissolves watershed cells into basin/subbasin polygons. |
| `merge_stream_edge_to_stream_segment.py` | Merges cell-to-cell stream edges into continuous stream segments. |

---

## 4. End-to-End Execution Pipeline

1. **Load & Compose Configuration:** `load_configuration("pyhexwatershed_<region>.yaml", **overrides)` resolves `paths.flowline` → `pyflowline` (`paths.basins` + `paths.mesh_configuration`) and instantiates `hexwatershedcase` with attached `pPyFlowline`.
2. **Setup (`case.setup()`):** Calls `self.pPyFlowline.pyflowline_setup()` and locates the C++ `hexwatershed` binary (user-provided via `paths.hexwatershed_bin` or packaged default).
3. **River Network & Mesh (`case.run_pyflowline()`):** Runs `pyflowline` (simplification, mesh generation via `pyearthmesh`, flowline–mesh intersection, conceptual topology) and returns mesh cells.
4. **Elevation Assignment (`case.assign_elevation_to_cells()` & `case.update_outlet()`):** Samples DEM raster elevations/profiles onto mesh cells and refines basin outlet cell IDs.
5. **Config Export (`case.export_config()`):** Writes user-facing `configuration.yaml` and refreshes internal C++ `configuration.json` + 7-key `configuration_basin.json`.
6. **C++ Solver (`case.run_hexwatershed()`):** Executes `hexwatershed configuration.json` for depression breaching, stream burning, flow direction, and drainage area computation.
7. **Analyze & Export (`case.analyze()`, `case.export()`, `case.plot()`):** Converts C++ `hexwatershed.json` into GeoJSON / GeoParquet vector layers and generates diagnostic visualizations.

---

## 5. Related Documentation
- [Unified Compositional YAML Configuration Architecture](yaml_configuration_architecture.md)
- [PyFlowline Architecture Reference](../../../pyflowline/docs/source/architecture.md)
- [PyEarthMesh Architecture Reference](../../../pyearthmesh/docs/source/architecture.md)
- [PyEarthMesh ConfigManager Architecture](../../../pyearthmesh/docs/source/config_manager_architecture.md)
