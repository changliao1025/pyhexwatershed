"""Unified Configuration Manager for PyHexWatershed.

Single-source configuration, path resolution, two-tier compiler,
and workflow factory using YAML (comment-enabled) for all user-facing
configuration files. JSON serialization is restricted strictly to the
internal C++ HexWatershed backend boundary (`_dump_backend_json`).

Standardized following the Unified Configuration Architecture Pattern Guide.
"""

from __future__ import annotations

import datetime
import importlib.resources as importlib_resources
import json
import os
import platform
from pathlib import Path
from typing import Any

try:
    import yaml

    HAVE_YAML = True
except ImportError:
    HAVE_YAML = False


# ==============================================================================
# 1. Project & Package Path Resolution
# ==============================================================================


def package_root(package_name: str = "pyhexwatershed") -> Path:
    """Get the installation root directory of the package."""
    try:
        return Path(str(importlib_resources.files(package_name))).resolve()
    except Exception:
        return Path(__file__).resolve().parents[1]


def project_root() -> Path:
    """Find repository root by searching upward for setup.py or pyproject.toml."""
    this_path = Path(__file__).resolve()
    for parent in this_path.parents:
        if (parent / "setup.py").exists() or (parent / "pyproject.toml").exists():
            return parent
    return package_root().parent


def join_project_path(*args: str) -> Path:
    """Join components of a path relative to the project root."""
    return project_root().joinpath(*args)


# ==============================================================================
# 2. Default Configuration Dictionaries
# ==============================================================================

from pyflowline.config.config_manager import DEFAULT_BASIN_CONFIG

DEFAULT_HEXWATERSHED_CONFIG: dict[str, Any] = {
    "iFlag_resample_method": 2,
    "iFlag_flowline": 1,
    "iFlag_global": 0,
    "iFlag_multiple_outlet": 0,
    "iFlag_elevation_profile": 0,
    "iFlag_stream_burning_topology": 1,
    "iFlag_force_watershed_boundary": 0,
    "iFlag_endorheic_lake": 0,
    "iFlag_user_provided_binary": 0,
    "iFlag_slurm": 0,
    "iFlag_save_elevation": 1,
    "nOutlet": 1,
    "iCase_index": 1,
    "dAccumulation_threshold": 100000.0,
    "dMissing_value_dem": -9999.0,
    "dBreach_threshold": 10.0,
    "sRegion": "susquehanna",
    "sModel": "pyhexwatershed",
    "sJob": "hexwatershed",
    "sDate": "20220202",
    "sWorkspace_input": "",
    "sWorkspace_output": "./output",
    "sFilename_model_configuration": "",
    "sFilename_dem": "",
    "sFilename_flowline_configuration": "",
    "sFilename_hexwatershed_bin": "",
}


# ==============================================================================
# 3. Path Resolution & Discovery Helpers
# ==============================================================================


def _select_platform_path(value: Any) -> str:
    """Resolve platform-specific dictionary or string path."""
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, str):
        return value
    if not isinstance(value, dict):
        raise ValueError("Path values must be strings or platform-specific mappings")

    current_platform = platform.system()  # 'Darwin', 'Linux', 'Windows'
    selected = value.get(current_platform, value.get("default", ""))
    if not isinstance(selected, str):
        raise ValueError(f"Path for {current_platform} must be a string")
    return selected


def _resolve_config_path(
    filename: str | Path,
    candidates: tuple[str, ...] = (
        "pyhexwatershed_config.yaml",
        "pyhexwatershed_config.yml",
        "workflow_config.yaml",
        "workflow_config.yml",
        "configuration.yaml",
        "configuration.yml",
    ),
) -> Path:
    """Resolve YAML configuration file path handling directories and missing extensions."""
    path = Path(filename).expanduser().resolve()
    if path.is_dir():
        for candidate_name in candidates:
            candidate = path / candidate_name
            if candidate.is_file():
                return candidate
        raise FileNotFoundError(
            f"No configuration file found in directory: {path}. Candidates checked: {candidates}"
        )
    if not path.is_file():
        for ext in (".yaml", ".yml"):
            candidate = path.with_suffix(ext)
            if candidate.is_file():
                return candidate
    return path


def _parse_config_file(path: Path) -> Any:
    """Parse a YAML configuration file, seamlessly allowing comments."""
    if not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {path}")

    ext = path.suffix.lower()
    if ext not in (".yaml", ".yml"):
        raise ValueError(
            f"Unsupported configuration file format {ext!r} for {path}. "
            "Only YAML (.yaml, .yml) files are supported."
        )

    if not HAVE_YAML:
        raise ImportError(
            "PyYAML is required to parse YAML configuration files. "
            "Please install pyyaml with `pip install pyyaml` or `conda install pyyaml`."
        )

    with path.open(encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    if raw is None:
        raw = {}
    return raw


def _clean_for_export(obj: Any) -> Any:
    """Recursively convert Path/numpy objects to strings/scalars and exclude internal objects."""
    import numpy as np

    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, dict):
        return {
            k: _clean_for_export(v)
            for k, v in obj.items()
            if k
            not in (
                "config_file",
                "pPyFlowline",
                "aBasin",
                "aFlowline_simplified",
                "aFlowline_conceptual",
                "aCellID_outlet",
                "aCell",
                "pRTree_mesh",
                "pRTree_flowline",
                "pRTree_edge",
                "pBoundary_wkt",
                "pBoundary",
                "pBoundary_polygon",
                "pProjection_model",
                "pProjection_reference",
                "_effective_config",
            )
            and not (k == "wkt" and isinstance(v, str) and len(v) > 200)
        }
    if isinstance(obj, list):
        return [_clean_for_export(v) for v in obj]
    return obj


def _dump_config_file(data: Any, path: Path) -> None:
    """Dump user-facing configuration data to a YAML file."""
    path = Path(path).expanduser().resolve()
    if path.suffix.lower() not in (".yaml", ".yml"):
        raise ValueError(
            f"Unsupported configuration file format {path.suffix!r} for {path}. "
            "Only YAML (.yaml, .yml) files are supported."
        )
    path.parent.mkdir(parents=True, exist_ok=True)

    if not HAVE_YAML:
        raise ImportError(
            "PyYAML is required to write YAML configuration files. "
            "Please install pyyaml with `pip install pyyaml`."
        )

    cleaned = _clean_for_export(data)
    with path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(cleaned, f, sort_keys=True, default_flow_style=False)


def _dump_backend_json(data: Any, path: Path) -> None:
    """Internal helper: dump runtime configuration JSON for the HexWatershed C++ binary."""
    path = Path(path).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    cleaned = _clean_for_export(data)
    with path.open("w", encoding="utf-8") as f:
        json.dump(cleaned, f, indent=4)


def _normalize_basin_dict(basin: dict[str, Any]) -> dict[str, Any]:
    """Normalize a basin dictionary from either sectioned YAML or flat keys."""
    res = DEFAULT_BASIN_CONFIG.copy()

    # Direct flat keys if provided
    for key, val in basin.items():
        if key in res:
            res[key] = val

    # Sectioned / friendly aliases
    if "id" in basin:
        res["lBasinID"] = int(basin["id"])
    if "basin_id" in basin:
        res["lBasinID"] = int(basin["basin_id"])

    outlet = basin.get("outlet", {})
    if isinstance(outlet, dict):
        if "longitude" in outlet:
            res["dLongitude_outlet_degree"] = float(outlet["longitude"])
        if "latitude" in outlet:
            res["dLatitude_outlet_degree"] = float(outlet["latitude"])

    if "accumulation_threshold" in basin:
        res["dAccumulation_threshold"] = float(basin["accumulation_threshold"])
    if "breach_threshold" in basin:
        res["dBreach_threshold"] = float(basin["breach_threshold"])
    if "cell_id_outlet" in basin:
        res["lCellID_outlet"] = int(basin["cell_id_outlet"])

    flags = basin.get("flags", {})
    if isinstance(flags, dict):
        if "endorheic" in flags:
            res["iFlag_endorheic"] = int(flags["endorheic"])

    paths = basin.get("paths", {})
    if isinstance(paths, dict):
        if "output_basin" in paths:
            res["sWorkspace_output_basin"] = _select_platform_path(paths["output_basin"])

    return res


# ==============================================================================
# 4. Two-Tier Compiler Boundary (WorkflowSpec & compile_workflow)
# ==============================================================================


class WorkflowSpec:
    """Mesh-agnostic front-end specification for a pyhexwatershed run.

    Tier 1 of the Two-Tier Compiler Pattern: captures user intent in a clean,
    human-readable structure without requiring backend-internal parameter names.
    """

    def __init__(
        self,
        case_index: int = 1,
        date: str | None = None,
        model: str = "pyhexwatershed",
        job: str | None = None,
        region: dict[str, Any] | None = None,
        resolutions: dict[str, Any] | None = None,
        paths: dict[str, Any] | None = None,
        flags: dict[str, Any] | None = None,
        basins: list[dict[str, Any]] | None = None,
    ):
        self.case_index = int(case_index)
        self.date = date
        self.model = model
        self.job = job or "hexwatershed"
        self.region = dict(region or {})
        self.resolutions = dict(resolutions or {})
        self.paths = dict(paths or {})
        self.flags = dict(flags or {})
        self.basins = list(basins or [])

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkflowSpec:
        workflow = data.get("workflow", {}) or {}
        return cls(
            case_index=workflow.get("case_index", data.get("iCase_index", 1)),
            date=workflow.get("date", data.get("sDate")),
            model=workflow.get("model", data.get("sModel", "pyhexwatershed")),
            job=workflow.get("job", data.get("sJob")),
            region=data.get("region", {}),
            resolutions=data.get("resolutions", {}),
            paths=data.get("paths", {}),
            flags=data.get("flags", {}),
            basins=data.get("basins", []),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow": {
                "case_index": self.case_index,
                "date": self.date,
                "model": self.model,
                "job": self.job,
            },
            "resolutions": self.resolutions,
            "region": self.region,
            "paths": self.paths,
            "flags": self.flags,
            "basins": self.basins,
        }


def compile_workflow(spec_or_config: dict[str, Any] | WorkflowSpec) -> dict[str, Any]:
    """Compile Tier 1 workflow specification into backend-native pyhexwatershed configuration.

    Supports both sectioned Tier 1 configurations ('workflow', 'resolutions',
    'region', 'paths', 'flags', 'basins') and flat native dictionaries.
    """
    if isinstance(spec_or_config, WorkflowSpec):
        raw = spec_or_config.to_dict()
    elif isinstance(spec_or_config, dict):
        raw = spec_or_config
    else:
        raise TypeError("spec_or_config must be a dictionary or WorkflowSpec")

    # Start with default configuration
    native = DEFAULT_HEXWATERSHED_CONFIG.copy()

    # Pass through any existing top-level native keys
    for k, v in raw.items():
        if k in native:
            native[k] = v

    # Section 1: workflow
    workflow = raw.get("workflow", {})
    if isinstance(workflow, dict) and workflow:
        if "case_index" in workflow:
            native["iCase_index"] = int(workflow["case_index"])
        if "date" in workflow and workflow["date"]:
            native["sDate"] = str(workflow["date"])
        if "model" in workflow:
            native["sModel"] = str(workflow["model"])
        if "job" in workflow:
            native["sJob"] = str(workflow["job"])
        elif "sJob" not in native or not native["sJob"]:
            native["sJob"] = "hexwatershed"
        if "region" in workflow:
            native["sRegion"] = str(workflow["region"])
        if "outlets" in workflow:
            native["nOutlet"] = int(workflow["outlets"])
        elif "nOutlet" in workflow:
            native["nOutlet"] = int(workflow["nOutlet"])

    # Section 2: resolutions
    resolutions = raw.get("resolutions", {})
    if isinstance(resolutions, dict) and resolutions:
        if (
            "accumulation_threshold" in resolutions
            and resolutions["accumulation_threshold"] is not None
        ):
            native["dAccumulation_threshold"] = float(resolutions["accumulation_threshold"])
        if "missing_value_dem" in resolutions and resolutions["missing_value_dem"] is not None:
            native["dMissing_value_dem"] = float(resolutions["missing_value_dem"])
        if "breach_threshold" in resolutions and resolutions["breach_threshold"] is not None:
            native["dBreach_threshold"] = float(resolutions["breach_threshold"])

    # Section 3: region
    region = raw.get("region", {})
    if isinstance(region, dict) and region:
        if "name" in region and region["name"]:
            native["sRegion"] = str(region["name"])

    # Section 4: flags
    flags = raw.get("flags", {})
    if isinstance(flags, dict) and flags:
        flag_map = {
            "flowline": "iFlag_flowline",
            "stream_burning_topology": "iFlag_stream_burning_topology",
            "resample_method": "iFlag_resample_method",
            "global": "iFlag_global",
            "multiple_outlet": "iFlag_multiple_outlet",
            "elevation_profile": "iFlag_elevation_profile",
            "save_elevation": "iFlag_save_elevation",
            "profile": "iFlag_profile",
            "force_watershed_boundary": "iFlag_force_watershed_boundary",
            "endorheic_lake": "iFlag_endorheic_lake",
            "user_provided_binary": "iFlag_user_provided_binary",
            "slurm": "iFlag_slurm",
        }
        for flag_k, native_k in flag_map.items():
            if flag_k in flags and flags[flag_k] is not None:
                native[native_k] = int(flags[flag_k])

        for k, v in flags.items():
            if k.startswith("iFlag_") and v is not None:
                native[k] = int(v)

    # Section 5: paths
    paths = raw.get("paths", {})
    if isinstance(paths, dict) and paths:
        path_map = {
            "workspace_input": "sWorkspace_input",
            "workspace_output": "sWorkspace_output",
            "workspace_data": "sWorkspace_data",
            "workspace_project": "sWorkspace_project",
            "workspace_bin": "sWorkspace_bin",
            "dem": "sFilename_dem",
            "basins": "sFilename_basins",
            "flowline": "sFilename_flowline_configuration",
            "flowline_configuration": "sFilename_flowline_configuration",
            "hexwatershed": "sFilename_hexwatershed_bin",
            "hexwatershed_bin": "sFilename_hexwatershed_bin",
            "model_configuration": "sFilename_model_configuration",
        }
        for path_k, native_k in path_map.items():
            if path_k in paths and paths[path_k] is not None:
                native[native_k] = _select_platform_path(paths[path_k])

        for k, v in paths.items():
            if k.startswith("sFilename_") or k.startswith("sWorkspace_"):
                native[k] = _select_platform_path(v)

        # Automatically enable user_provided_binary when a binary path is configured
        if native.get("sFilename_hexwatershed_bin"):
            if "user_provided_binary" not in flags and "iFlag_user_provided_binary" not in flags:
                native["iFlag_user_provided_binary"] = 1

    # Section 6: basins (inline list or single dict of basin specifications)
    basins = raw.get("basins") or raw.get("aBasin")
    if basins:
        if isinstance(basins, dict):
            basins = [basins]
        if isinstance(basins, list):
            compiled_basins = [_normalize_basin_dict(b) for b in basins if isinstance(b, dict)]
            native["aBasin"] = compiled_basins
            native["nOutlet"] = len(compiled_basins)
            if len(compiled_basins) > 1:
                native["iFlag_multiple_outlet"] = 1

    # Date normalization
    if not native.get("sDate"):
        pDate = datetime.datetime.today()
        native["sDate"] = f"{pDate.year:04d}{pDate.month:02d}{pDate.day:02d}"

    # Carry forward config_file reference if present
    if "config_file" in raw:
        native["config_file"] = raw["config_file"]
        native["sFilename_model_configuration"] = str(raw["config_file"])

    return native


# ==============================================================================
# 5. Loader & Workflow Factory
# ==============================================================================


def _resolve_path_value(value: Any, base_dir: Path) -> str:
    selected = _select_platform_path(value)
    if not selected:
        return ""
    p = Path(os.path.expandvars(selected)).expanduser()
    if not p.is_absolute():
        p = base_dir / p
    return str(p.resolve())


def load_workflow_config(filename: str | Path) -> dict[str, Any]:
    """Load a workflow YAML file, apply defaults, and resolve paths.

    Features:
        - Format: YAML (.yaml, .yml) with inline/block comments (#)
        - Directory discovery (checks for default configuration names)
        - Extensionless stem resolution (.yaml -> .yml)
        - Env var ($VAR), ~, and relative path resolution against config file location
        - Platform-specific path mapping resolution (Linux, Darwin, Windows, default)
        - Compositional loading of external standalone PyFlowline YAML (paths.flowline)
    """
    resolved_path = _resolve_config_path(filename)
    raw_dict = _parse_config_file(resolved_path)

    if not isinstance(raw_dict, dict):
        raise ValueError(f"Configuration in {resolved_path} must be a dictionary / mapping object")

    allowed_top_level = {
        "workflow",
        "resolutions",
        "region",
        "flags",
        "paths",
        "basins",
        "jigsaw",
        "preprocessing",
        "aBasin",
        "config_file",
    } | set(DEFAULT_HEXWATERSHED_CONFIG)
    unknown_sections = set(raw_dict) - allowed_top_level
    if unknown_sections:
        raise ValueError(
            f"Unknown top-level configuration section(s): {', '.join(sorted(unknown_sections))}"
        )

    raw_dict["config_file"] = resolved_path

    # Compile into native dictionary
    config = compile_workflow(raw_dict)

    # Resolve env vars, ~, and relative paths relative to configuration file directory
    base_dir = resolved_path.parent
    path_keys = [
        "sWorkspace_input",
        "sWorkspace_output",
        "sFilename_dem",
        "sFilename_basins",
        "sFilename_flowline_configuration",
        "sFilename_hexwatershed_bin",
    ]

    for key in path_keys:
        val = config.get(key)
        if val and isinstance(val, str):
            config[key] = _resolve_path_value(val, base_dir)

    # If inline basins are present, resolve relative paths inside each basin
    if "aBasin" in config and isinstance(config["aBasin"], list):
        basin_path_keys = [
            "sFilename_dam",
            "sFilename_flowline_filter",
            "sFilename_flowline_raw",
            "sFilename_flowline_topo",
            "sWorkspace_output_basin",
        ]
        for b in config["aBasin"]:
            if isinstance(b, dict):
                for bk in basin_path_keys:
                    b_val = b.get(bk)
                    if b_val and isinstance(b_val, str):
                        b[bk] = _resolve_path_value(b_val, base_dir)

    # If external basins file is referenced and nOutlet wasn't explicitly configured, inspect basin count
    workflow_raw = (
        raw_dict.get("workflow", {}) if isinstance(raw_dict.get("workflow"), dict) else {}
    )
    if (
        config.get("sFilename_basins")
        and not workflow_raw.get("outlets")
        and not workflow_raw.get("nOutlet")
    ):
        basin_file = Path(config["sFilename_basins"])
        if basin_file.is_file():
            basin_records = BasinConfigManager.load_config(basin_file)
            if isinstance(basin_records, list) and len(basin_records) > 0:
                config["nOutlet"] = len(basin_records)
                if len(basin_records) > 1:
                    config["iFlag_multiple_outlet"] = 1

    # If external standalone PyFlowline YAML is referenced, load it (which also loads paths.mesh)
    if config.get("sFilename_flowline_configuration"):
        flowline_file = Path(config["sFilename_flowline_configuration"])
        if flowline_file.suffix.lower() not in (".yaml", ".yml"):
            raise ValueError(
                f"Unsupported flowline configuration file format {flowline_file.suffix!r} "
                f"for {flowline_file}. Only YAML (.yaml, .yml) files are supported."
            )
        if not flowline_file.is_file():
            raise FileNotFoundError(f"Flowline configuration file does not exist: {flowline_file}")
        from pyflowline.config.config_manager import (
            load_workflow_config as load_flowline_workflow_config,
        )

        fl_cfg = load_flowline_workflow_config(flowline_file)
        # Keys that pyhexwatershed explicitly owns and must not be overwritten by flowline_file
        hw_owned_keys = {
            "sModel",
            "iCase_index",
            "sDate",
            "sJob",
            "sRegion",
            "sWorkspace_output",
            "sFilename_model_configuration",
            "config_file",
            "sFilename_hexwatershed",
            "sFilename_hexwatershed_bin",
            "sFilename_dem",
        }
        res_raw = (
            raw_dict.get("resolutions", {}) if isinstance(raw_dict.get("resolutions"), dict) else {}
        )
        flags_raw = raw_dict.get("flags", {}) if isinstance(raw_dict.get("flags"), dict) else {}
        explicit_keys = {
            "sMesh_type": "mesh_type" in workflow_raw or "sMesh_type" in raw_dict,
            "dResolution_meter": "meter" in res_raw or "dResolution_meter" in raw_dict,
            "nOutlet": (
                "outlets" in workflow_raw or "nOutlet" in workflow_raw or "nOutlet" in raw_dict
            ),
            "iFlag_multiple_outlet": (
                "multiple_outlet" in flags_raw
                or "iFlag_multiple_outlet" in flags_raw
                or "iFlag_multiple_outlet" in raw_dict
            ),
        }
        for k, v in fl_cfg.items():
            if k in hw_owned_keys:
                continue
            if k == "mesh_config":
                config["mesh_config"] = v
            elif k not in config or not config[k]:
                config[k] = v
            elif k in explicit_keys and not explicit_keys[k]:
                config[k] = v

    return config


def dump_workflow_config(
    config: dict[str, Any],
    filename: str | Path,
) -> None:
    """Dump a configuration dictionary to a YAML file."""
    _dump_config_file(config, Path(filename))


def _instantiate_workflow(aConfig: dict[str, Any], load_external_basins: bool = False) -> Any:
    """Instantiate and wire hexwatershedcase, flowlinecase, and basins from a compiled config."""
    from pyflowline.classes.basin import pybasin
    from pyflowline.classes.pycase import flowlinecase

    from pyhexwatershed.classes.pycase import hexwatershedcase

    oPyhexwatershed = hexwatershedcase(aConfig)
    fl_config_path = aConfig.get("sFilename_flowline_configuration", "")
    fl_input: Any = aConfig
    if fl_config_path and Path(fl_config_path).is_file():
        from pyflowline.config.config_manager import (
            load_workflow_config as load_flowline_workflow_config,
        )

        fl_input = load_flowline_workflow_config(fl_config_path)
    oPyflowline = flowlinecase(
        fl_input,
        iFlag_standalone_in=0,
        iFlag_create_directory_in=0,
        sModel_in="pyflowline",
        sWorkspace_output_in=oPyhexwatershed.sWorkspace_output_pyflowline,
    )

    oPyhexwatershed.pPyFlowline = oPyflowline
    effective = dict(aConfig)
    if fl_input is not aConfig and isinstance(fl_input, dict):
        effective["flowline_config"] = dict(fl_input)
    mesh_case = getattr(oPyflowline, "pMesh_case", None)
    if mesh_case is not None and isinstance(getattr(mesh_case, "config", None), dict):
        effective["mesh_config"] = dict(mesh_case.config)
    oPyhexwatershed._effective_config = effective
    oPyhexwatershed.aBasin.clear()

    if getattr(oPyflowline, "aBasin", None):
        for i, pBasin_fl in enumerate(oPyflowline.aBasin):
            sBasin = f"{i + 1:08d}"
            dummy_basin = {
                "lBasinID": getattr(pBasin_fl, "lBasinID", i + 1),
                "lCellID_outlet": getattr(pBasin_fl, "lCellID_outlet", -1),
                "dLongitude_outlet_degree": getattr(pBasin_fl, "dLongitude_outlet_degree", -9999.0),
                "dLatitude_outlet_degree": getattr(pBasin_fl, "dLatitude_outlet_degree", -9999.0),
                "dAccumulation_threshold": getattr(pBasin_fl, "dAccumulation_threshold", 100000.0),
                "dBreach_threshold": getattr(pBasin_fl, "dBreach_threshold", 5.0),
                "iFlag_endorheic": getattr(pBasin_fl, "iFlag_endorheic", 0),
                "sWorkspace_output_basin": str(
                    Path(oPyhexwatershed.sWorkspace_output_hexwatershed) / sBasin
                ),
            }
            oPyhexwatershed.aBasin.append(pybasin(dummy_basin, iFlag_create_directory_in=0))
    elif isinstance(aConfig.get("aBasin"), list) and len(aConfig["aBasin"]) > 0:
        for i, b in enumerate(aConfig["aBasin"]):
            sBasin = f"{i + 1:08d}"
            dummy_basin = dict(b)
            dummy_basin["sWorkspace_output_basin"] = str(
                Path(oPyhexwatershed.sWorkspace_output_hexwatershed) / sBasin
            )
            oPyhexwatershed.aBasin.append(pybasin(dummy_basin, iFlag_create_directory_in=0))
    elif (
        load_external_basins
        and oPyhexwatershed.iFlag_flowline == 1
        and oPyhexwatershed.sFilename_basins
        and os.path.exists(oPyhexwatershed.sFilename_basins)
    ):
        raw_basins = BasinConfigManager.load_config(oPyhexwatershed.sFilename_basins)
        basins_data = [raw_basins] if isinstance(raw_basins, dict) else (raw_basins or [])
        n_outlets = oPyhexwatershed.nOutlet if oPyhexwatershed.nOutlet > 0 else len(basins_data)
        for i in range(min(len(basins_data), n_outlets)):
            sBasin = f"{i + 1:08d}"
            dummy_basin = dict(basins_data[i])
            dummy_basin["sWorkspace_output_basin"] = str(
                Path(oPyhexwatershed.sWorkspace_output_hexwatershed) / sBasin
            )
            oPyhexwatershed.aBasin.append(pybasin(dummy_basin, iFlag_create_directory_in=0))
    else:
        dummy_basin = {
            "sWorkspace_output_basin": str(
                Path(oPyhexwatershed.sWorkspace_output_hexwatershed) / f"{1:08d}"
            )
        }
        oPyhexwatershed.aBasin.append(pybasin(dummy_basin, iFlag_create_directory_in=0))

    oPyflowline.nOutlet = len(oPyhexwatershed.aBasin)
    return oPyhexwatershed


def load_configuration(
    sFilename_configuration_in: str | Path,
    iCase_index_in: int | None = None,
    iFlag_stream_burning_topology_in: int | None = None,
    iFlag_elevation_profile_in: int | None = None,
    iFlag_force_watershed_boundary_in: int | None = None,
    sDate_in: str | None = None,
    sModel_in: str | None = None,
    sWorkspace_output_in: str | Path | None = None,
    **kwargs: Any,
) -> Any:
    """Read a PyHexWatershed model configuration from YAML.

    Supports:
        - YAML (.yaml / .yml) with comments (#)
        - Extensionless file paths and directory paths
        - Two-tier sectioned specification or flat dictionary
        - Runtime parameter overrides

    Returns:
        hexwatershedcase: Instantiated and configured hexwatershedcase object.
    """
    resolved_path = _resolve_config_path(sFilename_configuration_in)

    if not resolved_path.is_file():
        raise FileNotFoundError(f"Configuration file does not exist: {sFilename_configuration_in}")

    aConfig: dict[str, Any] = load_workflow_config(resolved_path)

    # Runtime argument overrides (legacy named arguments)
    if iCase_index_in is not None:
        aConfig["iCase_index"] = int(iCase_index_in)
    if iFlag_stream_burning_topology_in is not None:
        aConfig["iFlag_stream_burning_topology"] = int(iFlag_stream_burning_topology_in)
    if iFlag_elevation_profile_in is not None:
        aConfig["iFlag_elevation_profile"] = int(iFlag_elevation_profile_in)
    if iFlag_force_watershed_boundary_in is not None:
        aConfig["iFlag_force_watershed_boundary"] = int(iFlag_force_watershed_boundary_in)
    if sDate_in is not None:
        aConfig["sDate"] = str(sDate_in)
    if sModel_in is not None:
        aConfig["sModel"] = str(sModel_in)
    if sWorkspace_output_in is not None:
        aConfig["sWorkspace_output"] = str(sWorkspace_output_in)

    # General kwargs overrides (allowing modern parameter names)
    alias_map = {
        "case_index": "iCase_index",
        "date": "sDate",
        "workspace_output": "sWorkspace_output",
        "workspace_input": "sWorkspace_input",
        "force_watershed_boundary": "iFlag_force_watershed_boundary",
    }
    for k, v in kwargs.items():
        if v is not None:
            target_key = alias_map.get(k, k)
            if target_key.endswith("_in"):
                target_key = target_key[:-3]
            if target_key not in DEFAULT_HEXWATERSHED_CONFIG and target_key not in aConfig:
                raise ValueError(f"Unknown override parameter: {k!r}")
            aConfig[target_key] = v

    aConfig["sFilename_model_configuration"] = str(resolved_path)
    return _instantiate_workflow(aConfig, load_external_basins=True)


def create_workflow(
    config_or_path: str | Path | dict[str, Any] | WorkflowSpec, **kwargs: Any
) -> Any:
    """Factory function: load configuration and return instantiated hexwatershedcase."""
    if isinstance(config_or_path, (str, Path)):
        return load_configuration(config_or_path, **kwargs)
    elif isinstance(config_or_path, WorkflowSpec):
        config = compile_workflow(config_or_path)
    elif isinstance(config_or_path, dict):
        if "workflow" in config_or_path or "resolutions" in config_or_path:
            config = compile_workflow(config_or_path)
        else:
            config = config_or_path.copy()
    else:
        raise TypeError("config_or_path must be a path string, Path, dict, or WorkflowSpec")

    for k, v in kwargs.items():
        if v is not None:
            if k not in DEFAULT_HEXWATERSHED_CONFIG and k not in config:
                raise ValueError(f"Unknown override parameter: {k!r}")
            config[k] = v

    return _instantiate_workflow(config, load_external_basins=False)


# ==============================================================================
# 6. Basin & Hexwatershed Configuration Managers
# ==============================================================================


class BasinConfigManager:
    """Configuration manager for basin objects using YAML."""

    @staticmethod
    def get_default_config() -> dict[str, Any]:
        """Returns a dictionary with all default basin configuration values."""
        return DEFAULT_BASIN_CONFIG.copy()

    @staticmethod
    def create_template_config(
        basin_id: int = 1, custom_values: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Create a configuration dictionary for a basin with default values."""
        config = BasinConfigManager.get_default_config()
        config["lBasinID"] = int(basin_id)

        sWorkspace_output = Path.cwd()
        basin_folder = f"{basin_id:08d}"
        config["sWorkspace_output_basin"] = str(sWorkspace_output / basin_folder)

        if custom_values:
            for key, value in custom_values.items():
                if isinstance(value, Path):
                    value = str(value)
                config[key] = value

        return config

    @staticmethod
    def create_multiple_basins(
        sFilename_basins: str | Path,
        nBasin: int = 1,
        custom_values: dict[str, Any] | None = None,
    ) -> list[Any]:
        """Generate configuration for multiple basins and save to YAML."""
        from pyflowline.classes.basin import pybasin

        sFilename_basins_path = Path(sFilename_basins).expanduser().resolve()
        sFilename_basins_path.parent.mkdir(parents=True, exist_ok=True)

        aBasin_out = []
        basin_dicts = []
        for i in range(nBasin):
            aConfig_basin = BasinConfigManager.create_template_config(
                basin_id=i + 1, custom_values=custom_values
            )
            pBasin = pybasin(aConfig_basin, iFlag_create_directory_in=0)
            aBasin_out.append(pBasin)
            basin_dicts.append(aConfig_basin)

        _dump_config_file(basin_dicts, sFilename_basins_path)

        return aBasin_out

    @staticmethod
    def load_config(filename: str | Path) -> list[dict[str, Any]] | dict[str, Any]:
        """Load basin configuration from a YAML file."""
        resolved = _resolve_config_path(
            filename,
            candidates=("basins.yaml", "basins.yml"),
        )
        data = _parse_config_file(resolved)
        if isinstance(data, list):
            return [_normalize_basin_dict(b) for b in data]
        if isinstance(data, dict):
            return _normalize_basin_dict(data)
        return data

    @staticmethod
    def dump_config(config: Any, filename: str | Path) -> None:
        """Dump basin configuration to a YAML file."""
        _dump_config_file(config, Path(filename))


class HexwatershedConfigManager:
    """Configuration manager for PyHexWatershed using YAML."""

    @staticmethod
    def get_default_config() -> dict[str, Any]:
        """Returns a dictionary with all default configuration values."""
        return DEFAULT_HEXWATERSHED_CONFIG.copy()

    @staticmethod
    def create_template_config(
        output_filename: str | Path,
        custom_values: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Create a YAML configuration file with default values, optionally customized."""
        config = HexwatershedConfigManager.get_default_config()
        config["sWorkspace_input"] = str(Path.cwd() / "input")
        config["sWorkspace_output"] = str(Path.cwd() / "output")
        config["sFilename_model_configuration"] = str(output_filename)

        if custom_values:
            for key, value in custom_values.items():
                if isinstance(value, Path):
                    value = str(value)
                config[key] = value

        dest = Path(output_filename).expanduser().resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)

        _dump_config_file(config, dest)
        return config

    @staticmethod
    def load_config(filename: str | Path) -> dict[str, Any]:
        """Load PyHexWatershed configuration from a YAML file."""
        return load_workflow_config(filename)

    @staticmethod
    def dump_config(config: dict[str, Any], filename: str | Path) -> None:
        """Dump PyHexWatershed configuration to a YAML file."""
        dump_workflow_config(config, filename)


# ==============================================================================
# 7. Backward-Compatibility Helper Functions
# ==============================================================================


def create_basin_configuration(
    filename: str | Path,
    n_basins: int = 1,
    custom_values: dict[str, Any] | None = None,
) -> list[Any]:
    """Generate a basin YAML configuration file."""
    return BasinConfigManager.create_multiple_basins(
        filename, n_basins, custom_values=custom_values
    )


def create_configuration(
    filename: str | Path,
    case_index: int = 1,
    date: str | None = None,
    region_name: str = "susquehanna",
    workspace_input: str | Path | None = None,
    workspace_output: str | Path | None = None,
    n_outlets: int = 1,
    flowline_config: str | Path | None = None,
    sectioned: bool = True,
    **kwargs: Any,
) -> dict[str, Any]:
    """Generate a PyHexWatershed YAML configuration file.

    Supports:
        - YAML (.yaml / .yml): human-friendly, sectioned (default) or flat format
        - Automatic creation of accompanying basin YAML configuration file
    """
    dest_path = Path(filename).expanduser().resolve()
    if dest_path.suffix.lower() not in (".yaml", ".yml"):
        raise ValueError(
            f"Unsupported configuration file format {dest_path.suffix!r} for {dest_path}. "
            "Only YAML (.yaml, .yml) files are supported."
        )
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    allowed_kwargs = set(DEFAULT_HEXWATERSHED_CONFIG) | {"hexwatershed_bin"}
    unknown_kwargs = set(kwargs) - allowed_kwargs
    if unknown_kwargs:
        raise ValueError(f"Unknown configuration parameter(s): {', '.join(sorted(unknown_kwargs))}")

    sFilename_basins = str(dest_path.parent / f"{dest_path.stem}_basins.yaml")
    create_basin_configuration(sFilename_basins, n_outlets)

    date_str = date or datetime.datetime.today().strftime("%Y%m%d")
    ws_in = str(workspace_input) if workspace_input else str(dest_path.parent / "input")
    ws_out = str(workspace_output) if workspace_output else str(dest_path.parent / "output")

    if sectioned:
        config_data: dict[str, Any] = {
            "workflow": {
                "model": "pyhexwatershed",
                "case_index": int(case_index),
                "date": date_str,
                "job": kwargs.get("sJob", "pyhexwatershed"),
                "region": region_name,
            },
            "resolutions": {
                "accumulation_threshold": float(kwargs.get("dAccumulation_threshold", 100000.0)),
                "breach_threshold": float(kwargs.get("dBreach_threshold", 10.0)),
                "missing_value_dem": float(kwargs.get("dMissing_value_dem", -9999.0)),
            },
            "flags": {
                "flowline": bool(kwargs.get("iFlag_flowline", 1)),
                "resample_method": int(kwargs.get("iFlag_resample_method", 2)),
                "global": bool(kwargs.get("iFlag_global", 0)),
                "multiple_outlet": bool(kwargs.get("iFlag_multiple_outlet", 0)),
                "elevation_profile": bool(kwargs.get("iFlag_elevation_profile", 0)),
                "stream_burning_topology": bool(kwargs.get("iFlag_stream_burning_topology", 1)),
                "save_elevation": bool(kwargs.get("iFlag_save_elevation", 1)),
                "force_watershed_boundary": bool(kwargs.get("iFlag_force_watershed_boundary", 0)),
                "endorheic_lake": bool(kwargs.get("iFlag_endorheic_lake", 0)),
            },
            "paths": {
                "workspace_input": ws_in,
                "workspace_output": ws_out,
                "dem": str(kwargs.get("sFilename_dem", ws_in + "/dem_ext.tif")),
                "basins": sFilename_basins,
            },
        }
        if flowline_config is not None:
            config_data["paths"]["flowline"] = str(flowline_config)
        if "hexwatershed_bin" in kwargs or "sFilename_hexwatershed_bin" in kwargs:
            bin_path = str(
                kwargs.get("hexwatershed_bin") or kwargs.get("sFilename_hexwatershed_bin")
            )
            config_data["paths"]["hexwatershed_bin"] = bin_path
            config_data["flags"]["user_provided_binary"] = True
    else:
        config_data = HexwatershedConfigManager.get_default_config()
        config_data["sWorkspace_input"] = ws_in
        config_data["sWorkspace_output"] = ws_out
        config_data["sFilename_model_configuration"] = str(dest_path)
        config_data["sFilename_basins"] = sFilename_basins
        config_data["iCase_index"] = case_index
        config_data["sDate"] = date_str
        config_data["sRegion"] = region_name
        config_data["nOutlet"] = n_outlets
        if flowline_config is not None:
            config_data["sFilename_flowline_configuration"] = str(flowline_config)
        for k, v in kwargs.items():
            config_data[k] = v
        if "hexwatershed_bin" in kwargs:
            config_data["sFilename_hexwatershed_bin"] = str(kwargs["hexwatershed_bin"])
            config_data["iFlag_user_provided_binary"] = 1

    _dump_config_file(config_data, dest_path)
    return config_data


__all__ = [
    "DEFAULT_BASIN_CONFIG",
    "DEFAULT_HEXWATERSHED_CONFIG",
    "BasinConfigManager",
    "HexwatershedConfigManager",
    "WorkflowSpec",
    "compile_workflow",
    "create_basin_configuration",
    "create_configuration",
    "create_workflow",
    "dump_workflow_config",
    "join_project_path",
    "load_configuration",
    "load_workflow_config",
    "package_root",
    "project_root",
]
