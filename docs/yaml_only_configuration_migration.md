# Migration to YAML-Only User Configuration

## Overview

PyHexWatershed has migrated to a sectioned, comment-friendly YAML workflow configuration format (`pyyaml` is already a required dependency in `setup.py` and `conda-recipe/meta.yaml`). Maintaining parallel JSON-based user configuration adds unnecessary duplication across `config_manager.py`, `examples/`, and `tests/`.

This document outlines how to **drop user-facing JSON configuration** while **preserving internal JSON serialization** strictly at the boundary with the `hexwatershed` C++ executable.

---

## 1. What Must Remain JSON (C++ Backend Boundary)

The `hexwatershed` C++ binary still requires JSON inputs and produces JSON data files. These are internal runtime/IPC artifacts, not user-facing configurations, and must be preserved:

1. **Runtime backend configuration (`configuration.json`)**:
   - `pyhexwatershed_generate_bash_script()` invokes `./hexwatershed <sWorkspace_output>/configuration.json`.
   - `hexwatershedcase` must continue generating `configuration.json` in `sWorkspace_output` prior to executing the C++ binary.
2. **Basin JSON referenced by `sFilename_basins`**:
   - Inside `configuration.json`, `sFilename_basins` must point to a JSON basin configuration file (`configuration_basin.json`) readable by the C++ executable.
   - `pyhexwatershed` owns writing `configuration_basin.json` directly from `self.pPyFlowline.aBasin` via `_export_backend_json()`, completely decoupling it from `pyflowline`'s own YAML-only config migration.
3. **Model data exchange JSON files**:
   - Runtime mesh, flowline, and watershed files (`mesh_info.json`, `flowline_info.json`, `hexwatershed.json`, `watershed.json`, `stream_edge.json`, `animation.json`, and `tojson()`).

---

## 2. What Will Be Dropped (User-Facing JSON Configuration)

### A. Legacy Example JSON Config Files
All example configurations already have `.yaml` equivalents and the example runner scripts already load YAML. Remove the 7 legacy `.json` files:
- `examples/template.json`
- `examples/template_basins.json`
- `examples/susquehanna/pyhexwatershed_susquehanna_basins.json`
- `examples/susquehanna/pyhexwatershed_susquehanna_hexagon.json`
- `examples/susquehanna/pyhexwatershed_susquehanna_latlon.json`
- `examples/susquehanna/pyhexwatershed_susquehanna_mpas.json`
- `examples/susquehanna/pyhexwatershed_susquehanna_square.json`

### B. `pyhexwatershed/config/config_manager.py` & `__init__.py`
- **Unified `config/` package**: Renamed `pyhexwatershed/configuration/` to `pyhexwatershed/config/` (matching `pyearthmesh` and `pyflowline`) with zero `sys.modules` shims or package-prefixed duplicate aliases.
- **`_resolve_config_path` & `BasinConfigManager.load_config`**: Remove `.json` candidate filenames and extension fallbacks (YAML `.yaml` / `.yml` only).
- **`_parse_config_file`**: Parse YAML only and raise a clear `ValueError` if a `.json` configuration path is passed.
- **`_dump_config_file`**: Write YAML only for user-facing configuration; provide a dedicated internal `_dump_backend_json()` helper for C++ backend JSON serialization.
- **`create_configuration`, `create_basin_configuration`, `HexwatershedConfigManager`, `BasinConfigManager`, `dump_workflow_config`**: Always emit `.yaml` configs and `*_basins.yaml` files.
- **No legacy disk-mutation helpers or shims**: Removed `change_json_key_value`, `change_config_key_value`, `path_manager`, `pyhexwatershed_read_configuration_file`, `create_model_configuration`, and all `*_template_configuration_file` aliases in favor of the canonical 9-function `<pkg>.config` API (`create_configuration`, `load_configuration`, `create_workflow`, `load_workflow_config`, `dump_workflow_config`, `compile_workflow`, `package_root`, `project_root`, `join_project_path`).

### C. `pyhexwatershed/classes/pycase.py` & `_hpc.py`
- **`pyhexwatershed_export_config()`**: Default to YAML (`configuration.yaml`) as the user-facing configuration export, while still ensuring the internal `configuration.json` (with JSON `sFilename_basins`) is written for the C++ backend.
- **Automatic backend JSON export**: Ensure `pyhexwatershed_generate_bash_script()` (called by `pyhexwatershed_run_hexwatershed()`) automatically writes `configuration.json` via an internal `_export_backend_json()` helper if needed, so users only need `case.export_config()` (or nothing extra before `case.run_hexwatershed()`).
- **Update callers**: Update `examples/susquehanna/run_simulation_*.py` and `pyhexwatershed/classes/_hpc.py` to call `export_config()` instead of `export_config_to_json()`.

### D. Tests & Docs
- Update `tests/test_config_manager.py` to test YAML-only user configuration (and verify that `.json` config input is rejected with a clear error) while keeping assertions that `configuration.json` is generated for the C++ backend.
- Update `examples/README.md` comments/references to reflect YAML-only user configuration.

---

## 3. Risks & Considerations

- **`pyflowline` decoupling**: Because `pyflowline` is also dropping JSON configuration, `pyhexwatershed` no longer calls `pPyFlowline.pyflowline_export_basin_config_to_json()`. Instead, `_export_backend_json()` serializes `self.pPyFlowline.aBasin` directly to `configuration_basin.json` using `pBasin.tojson()`.
- **Breaking change for external scripts**: External scripts importing `pyhexwatershed.configuration`, passing `.json` config files, or calling `change_*_key_value` must migrate to `pyhexwatershed.config`, `.yaml` configs, and in-memory `load_configuration(path, ...)` overrides.

---

## 4. Verification Plan

1. Verify all 7 legacy `.json` config files are removed from `examples/`.
2. Run the full unit test suite (`tests/test_config_manager.py` and `tests/test_assign_elevation_profile.py`) in the `pyflowline` Conda environment.
3. Confirm that `export_config()` writes `configuration.yaml` AND `configuration.json` (with a valid JSON `sFilename_basins` path for the C++ backend).
4. Confirm that passing a `.json` config file to `load_configuration()` raises a clear `ValueError`.
