# Workflow & Configuration Design Review (`pyhexwatershed` → `pyflowline` → `pyearthmesh`)

> Engineering review of the 3-layer compositional YAML workflow and OOP delegation architecture across **PyHexWatershed**, **PyFlowline**, and **PyEarthMesh**.

---

## 1. What Works Well

- **Sound domain separation:** Splitting mesh generation (`pyearthmesh`), river topology (`pyflowline`), and watershed/DEM/C++ execution (`pyhexwatershed`) keeps each YAML file small (~40 lines for `pyhexwatershed`), readable, and standalone-runnable.
- **YAML-only user surface + isolated C++ JSON boundary:** Moving JSON strictly behind `_export_backend_json()` with a 7-key projection for `configuration_basin.json` removes dual-format maintenance across user configs, examples, and tests.
- **Relative & cross-platform path resolution:** Resolving paths relative to the YAML file's parent directory (with `Darwin` / `Linux` / `Windows` / `default` mappings and `$VAR` / `~` expansion) works cleanly for macOS-to-HPC workflows.

---

## 2. Critical Weaknesses

### 2.1 Leaky Dependency Inversion on `pybasin`
Because `pyhexwatershed` reuses `pyflowline`'s `pybasin` class directly, watershed-only parameters (`dAccumulation_threshold`, `dBreach_threshold`, `iFlag_endorheic`) had to be pushed **down** into `pyflowline` (`pybasin` and `DEFAULT_BASIN_CONFIG`) even though `pyflowline` never uses them.
- **Risk:** Lower layers (`pyflowline`) accumulate upper-layer (`pyhexwatershed`) concepts.
- **Remediation:** Either have `pybasin` preserve an opaque `extra` / `watershed` dict, or wrap `pybasin` in `pyhexwatershed` via composition (`WatershedBasin(flowline_basin, breach_threshold=..., ...)`).

### 2.2 Untyped Flat Dicts ("Pseudo Two-Tier") & Silent Drift
The user-facing YAML is sectioned, but `compile_workflow()` immediately flattens everything into a raw `dict[str, Any]` of Hungarian-notation keys (`iFlag_*`, `dResolution_*`, `sFilename_*`), and `__init__` manually unpacks 30–50 keys with `if "key" in aConfig_in:`.
- **Observed failures:**
  - Unknown or misspelled YAML sections/keys are silently ignored instead of raising `ValueError`.
  - `pyflowline`'s `DEFAULT_BASIN_CONFIG` silently carried swapped defaults (`-90.0` / `90.0`).
  - `flowlinecase.__init__` failed with `AttributeError: dThreshold_min_edge_length` when invoked from `pyhexwatershed` due to the lack of a typed cross-package contract.

### 2.3 Precedence & Effective-Config Opacity
A single run combines values from up to **6 sources**:
`pyearthmesh.yaml` → `pyflowline.yaml` → `basins.yaml` → `pyhexwatershed.yaml` → `hw_owned_keys` / `explicit_keys` merge rules → `load_configuration(..., **kwargs)` runtime overrides.
- Without writing an **`effective_config.yaml`** at run start (per `YAML_CONFIG_STANDARD.md` §1.6), debugging which file or override won during an HPC run is difficult.

### 2.4 Constructor Side Effects & Soft Failures
- `hexwatershedcase.__init__` creates directories on disk (`mkdir(parents=True, exist_ok=True)`) and mutates `self.sWorkspace_output` into `<workspace>/<sCase>`, preventing side-effect-free inspection or dry runs.
- Missing critical inputs (DEM, binary, basins) often print warnings and mutate flags (e.g., flipping `iFlag_user_provided_binary = 0`) instead of raising explicit errors.
- `hexwatershedcase.__init__` constructs 8 output filenames using `aConfig_in.get("sMesh_type", "hexagon")` *before* `pPyFlowline` is attached, while `self.sMesh_type` delegates to `self.pPyFlowline.sMesh_type` *after* — if those differ, output filenames and `self.sMesh_type` silently diverge.

### 2.5 Implicit, Unversioned C++ JSON Contract
The C++ `hexwatershed` binary reads ~22 keys from `configuration.json` (`src/domain/domain_read.cpp`) and 7 keys from `configuration_basin.json` (`src/json/basin.cpp`) by exact string name, silently falling back to defaults or empty paths if a key is omitted.
- Removing keys like `sMesh_type` or `dAccumulation_threshold` from Python can silently break the C++ binary without failing any Python unit test.

### 2.6 No Cross-Package Contract Tests
All three packages (`pyearthmesh`, `pyflowline`, `pyhexwatershed`) evolve together, yet regressions across package boundaries (such as `dThreshold_min_edge_length` in `flowlinecase`) are not caught automatically before merge.

---

## 3. Prioritized Action Plan

| Priority | Action | Impact |
| :--- | :--- | :--- |
| **P0** | **Emit `effective_config.yaml` on run start / `setup()`** via `dump_workflow_config` | Full reproducibility and instant debugging of 3-layer precedence & overrides. |
| **P1** | **Add strict YAML schema & `kwargs` validation** in `load_workflow_config`, `load_configuration`, and `create_configuration` (reject unknown top-level sections/kwargs with `ValueError`) | Catches typos and stale config keys immediately (full compliance with `YAML_CONFIG_STANDARD.md` §3.2.4). |
| **P1** | **Add a C++ backend JSON contract test** in `tests/test_config_manager.py` asserting every required key in `domain_read.cpp` and `basin.cpp` is present in `_export_backend_json()` output | Prevents accidental regressions at the Python ↔ C++ boundary. |
| **P2** | **Move directory creation out of `__init__` into `setup()`** and derive mesh-prefixed output filenames after `pPyFlowline` is attached (or via properties) | Eliminates constructor side effects and `sMesh_type` mismatch risks. |
| **P3** | **Add cross-package integration CI** running `pyhexwatershed` config/workflow tests against `pyflowline` and `pyearthmesh` development branches | Catches cross-repo interface drift before release. |

---

## 4. Overall Assessment

- **Conceptual 3-Layer Split:** **7.5 / 10** — clean domain boundaries and intuitive standalone-to-composed workflow.
- **Implementation Boundary Hardening:** **5.5 / 10** — currently weakened by untyped dicts, missing strict validation, no `effective_config.yaml`, and no C++/cross-package contract tests (readily improvable to **8.5 / 10** with the P0–P2 items above).
