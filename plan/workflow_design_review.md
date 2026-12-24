# Workflow & Configuration Design Review (`pyhexwatershed` → `pyflowline` → `pyearthmesh`)

> Engineering review of the 3-layer compositional YAML workflow and OOP delegation architecture across **PyHexWatershed**, **PyFlowline**, and **PyEarthMesh** (updated after the P0/P1/P2 hardening upgrades).

---

## 1. What Works Well

- **Sound domain separation:** Splitting mesh generation (`pyearthmesh`), river topology (`pyflowline`), and watershed/DEM/C++ execution (`pyhexwatershed`) keeps each YAML file small (~40 lines for `pyhexwatershed`), readable, and standalone-runnable.
- **YAML-only user surface + isolated C++ JSON boundary:** Moving JSON strictly behind `_export_backend_json()` with a 7-key projection for `configuration_basin.json` removes dual-format maintenance across user configs, examples, and tests.
- **Strict YAML schema & `kwargs` validation (upgraded):** All three packages now reject unknown top-level sections, unknown `kwargs` overrides, and non-YAML extensions (`.yaml` / `.yml` only) with `ValueError`.
- **Reproducibility via `effective_config.yaml` (upgraded):** `setup()` in `pyhexwatershed`, `pyflowline`, and `pyearthmesh` writes `<workspace_output>/effective_config.yaml` capturing the final resolved, merged configuration across layers.
- **Side-effect-free loading & lazy filenames (upgraded):** `hexwatershedcase.__init__` and `load_configuration()` no longer create directories on disk (moved into `setup()`), and all 7 mesh-prefixed output filenames (`sFilename_elevation`, `sFilename_flow_direction`, etc.) are lazy `@property` accessors backed by `self.sMesh_type` (delegated to `pPyFlowline`).
- **Relative & cross-platform path resolution:** Resolving paths relative to the YAML file's parent directory (with `Darwin` / `Linux` / `Windows` / `default` mappings and `$VAR` / `~` expansion) works cleanly for macOS-to-HPC workflows.

---

## 2. Remaining Weaknesses

### 2.1 Leaky Dependency Inversion on `pybasin`
Because `pyhexwatershed` reuses `pyflowline`'s `pybasin` class directly, watershed-only parameters (`dAccumulation_threshold`, `dBreach_threshold`, `iFlag_endorheic`) live in `pyflowline` (`pybasin` and `DEFAULT_BASIN_CONFIG`) even though `pyflowline` never uses them.
- **Risk:** Lower layers (`pyflowline`) carry upper-layer (`pyhexwatershed`) concepts.
- **Remediation:** Either have `pybasin` preserve an opaque `extra` / `watershed` dict, or wrap `pybasin` in `pyhexwatershed` via composition (`WatershedBasin(flowline_basin, breach_threshold=..., ...)`).

### 2.2 Untyped Flat Dicts ("Pseudo Two-Tier")
While top-level sections and `kwargs` are now strictly validated, `compile_workflow()` still lowers into an untyped `dict[str, Any]` of Hungarian-notation keys (`iFlag_*`, `dResolution_*`, `sFilename_*`), and `__init__` manually unpacks keys with `if "key" in aConfig_in:`.
- **Observed failure:** `flowlinecase.__init__` currently fails with `AttributeError: dThreshold_min_edge_length` at `pyflowline/classes/pycase.py:415` when driven from `pyhexwatershed` on the legacy Susquehanna config.

### 2.3 Implicit, Unversioned C++ JSON Contract
The C++ `hexwatershed` binary reads ~22 keys from `configuration.json` (`src/domain/domain_read.cpp`) and 7 keys from `configuration_basin.json` (`src/json/basin.cpp`) by exact string name, silently falling back to defaults or empty paths if a key is omitted.
- Without a dedicated Python ↔ C++ contract test, accidentally dropping a key like `sMesh_type` or `dAccumulation_threshold` can break the C++ binary silently.

### 2.4 No Cross-Package Integration CI
All three packages (`pyearthmesh`, `pyflowline`, `pyhexwatershed`) evolve together, yet regressions across package boundaries (such as `dThreshold_min_edge_length` in `flowlinecase`) are not caught automatically before merge.

---

## 3. Action Plan Status

| Priority | Status | Action | Impact |
| :--- | :--- | :--- | :--- |
| **P0** | **Done** | Emit `effective_config.yaml` in `setup()` across `pyhexwatershed`, `pyflowline`, and `pyearthmesh` | Full reproducibility and clear debugging of 3-layer precedence & overrides. |
| **P1** | **Done** | Strict YAML top-level section & `kwargs` validation across all 3 packages | Catches typos and stale config keys immediately (`YAML_CONFIG_STANDARD.md` §3.2.4). |
| **P2** | **Done** | Move directory creation out of `__init__` / `load_configuration()` into `setup()` and compute mesh-prefixed output filenames lazily via `@property` | Side-effect-free loading and zero `sMesh_type` vs filename drift. |
| **P1** | **Open** | Add a C++ backend JSON contract test in `tests/test_config_manager.py` asserting every required key in `domain_read.cpp` and `basin.cpp` is present in `_export_backend_json()` output | Prevents silent regressions at the Python ↔ C++ boundary. |
| **P2** | **Open** | Fix `dThreshold_min_edge_length` in `pyflowline/classes/pycase.py:415` and decouple watershed-only fields from `pybasin` | Restores 100% test pass rate and clean downward dependency direction. |
| **P3** | **Open** | Add cross-package integration CI running `pyhexwatershed` config/workflow tests against `pyflowline` and `pyearthmesh` `development` branches | Catches cross-repo interface drift before release. |

---

## 4. Overall Assessment

- **Conceptual 3-Layer Split:** **8.0 / 10** — clean domain boundaries, single-owner configs, and clear standalone-to-composed workflow.
- **Implementation Boundary Hardening:** **7.5 / 10** *(up from 5.5 / 10)* — strict validation, `effective_config.yaml`, and side-effect-free loading with lazy filenames are now in place; adding the C++ JSON contract test, fixing `dThreshold_min_edge_length`, and enabling cross-package CI will bring this to **9.0 / 10**.
