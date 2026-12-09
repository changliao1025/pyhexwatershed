"""Configuration and two-tier workflow subsystem for PyHexWatershed.

Uses YAML (comment-enabled, user-friendly) configuration files for case and
basin setups. Runtime JSON export is handled internally for the HexWatershed
C++ binary.
"""

from __future__ import annotations

from pyhexwatershed.config import config_manager
from pyhexwatershed.config.config_manager import (
    DEFAULT_BASIN_CONFIG,
    DEFAULT_HEXWATERSHED_CONFIG,
    BasinConfigManager,
    HexwatershedConfigManager,
    WorkflowSpec,
    compile_workflow,
    create_basin_configuration,
    create_configuration,
    create_workflow,
    dump_workflow_config,
    join_project_path,
    load_configuration,
    load_workflow_config,
    package_root,
    project_root,
)

__version__ = "0.3.10"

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
    "config_manager",
]
