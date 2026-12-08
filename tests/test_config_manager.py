"""Unit tests for PyHexWatershed unified configuration manager.

Tests path discovery, YAML-only user configuration, internal C++ backend JSON
export, two-tier workflow compilation, cross-platform path mapping, and
backward-compatible module shims.
"""

from __future__ import annotations

import json
import os
import platform
import tempfile
import unittest
from pathlib import Path
from typing import Any

import pyhexwatershed
from pyhexwatershed import config, configuration
from pyhexwatershed.configuration import (
    DEFAULT_BASIN_CONFIG,
    DEFAULT_HEXWATERSHED_CONFIG,
    BasinConfigManager,
    HexwatershedConfigManager,
    WorkflowSpec,
    change_config_key_value,
    compile_workflow,
    create_model_configuration,
    create_workflow,
    dump_pyhexwatershed_config,
    dump_workflow_config,
    join_project_path,
    load_configuration,
    load_pyhexwatershed_config,
    load_workflow_config,
    package_root,
    path_manager,
    project_root,
    pyhexwatershed_package_root,
    pyhexwatershed_project_root,
    pyhexwatershed_read_configuration_file,
    pyhexwatershed_read_model_configuration_file,
)
from pyhexwatershed.configuration.config_manager import (
    _dump_backend_json,
    _dump_config_file,
    _normalize_basin_dict,
    _parse_config_file,
    _resolve_config_path,
    _select_platform_path,
)


class TestConfigManager(unittest.TestCase):
    def test_package_and_project_roots(self):
        pkg = package_root()
        self.assertIsInstance(pkg, Path)
        self.assertTrue(pkg.is_dir())

        proj = project_root()
        self.assertIsInstance(proj, Path)
        self.assertTrue(proj.is_dir())

        joined = join_project_path("pyhexwatershed", "configuration")
        self.assertIsInstance(joined, Path)
        self.assertTrue(joined.exists())

        # Legacy path_manager namespace
        self.assertEqual(path_manager.pyhexwatershed_project_root(), proj)
        self.assertEqual(path_manager.pyhexwatershed_package_root(), pkg)

    def test_select_platform_path(self):
        mapping = {
            "Darwin": "/Users/test/data",
            "Linux": "/home/test/data",
            "Windows": "C:\\data",
            "default": "./data",
        }
        resolved = _select_platform_path(mapping)
        system = platform.system()
        expected = mapping.get(system, mapping["default"])
        self.assertEqual(resolved, expected)

        # Plain string and Path passthrough
        self.assertEqual(_select_platform_path("/my/path"), "/my/path")
        self.assertEqual(_select_platform_path(Path("/my/path")), "/my/path")

    def test_workflow_spec_and_compile(self):
        spec = WorkflowSpec(
            mesh_type="MPAS",
            case_index=2,
            date="20261104",
            resolutions={"meter": 3000.0, "degree": 0.05, "accumulation_threshold": 50000.0},
            region={
                "name": "test_domain",
                "bbox": {"left": -80, "right": -75, "bottom": 39, "top": 43},
            },
            flags={"create_mesh": True, "elevation_profile": True, "use_mesh_dem": True},
            paths={"dem": "./dem.tif", "workspace_output": "./output"},
        )

        compiled = compile_workflow(spec)
        self.assertEqual(compiled["sMesh_type"], "mpas")
        self.assertEqual(compiled["iMesh_type"], 4)
        self.assertEqual(compiled["iCase_index"], 2)
        self.assertEqual(compiled["sDate"], "20261104")
        self.assertEqual(compiled["dResolution_meter"], 3000.0)
        self.assertEqual(compiled["dResolution_degree"], 0.05)
        self.assertEqual(compiled["dAccumulation_threshold"], 50000.0)
        self.assertEqual(compiled["dLongitude_left"], -80.0)
        self.assertEqual(compiled["dLongitude_right"], -75.0)
        self.assertEqual(compiled["dLatitude_bot"], 39.0)
        self.assertEqual(compiled["dLatitude_top"], 43.0)
        self.assertEqual(compiled["iFlag_create_mesh"], 1)
        self.assertEqual(compiled["iFlag_elevation_profile"], 1)
        self.assertEqual(compiled["iFlag_use_mesh_dem"], 1)
        self.assertEqual(compiled["sFilename_dem"], "./dem.tif")
        self.assertEqual(compiled["sWorkspace_output"], "./output")

    def test_yaml_parsing_and_json_rejection(self):
        data = {
            "workflow": {
                "model": "pyhexwatershed",
                "mesh_type": "hexagon",
                "case_index": 1,
                "date": "20220801",
            },
            "resolutions": {"meter": 5000.0},
            "flags": {"create_mesh": 1},
            "paths": {"dem": "dem.tif"},
        }

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)

            # Test YAML
            yaml_file = tmp_path / "config.yaml"
            _dump_config_file(data, yaml_file)
            self.assertTrue(yaml_file.exists())
            loaded_yaml = _parse_config_file(yaml_file)
            self.assertEqual(loaded_yaml["workflow"]["mesh_type"], "hexagon")

            # Test user-facing JSON config is rejected
            json_file = tmp_path / "config.json"
            with self.assertRaises(ValueError):
                _dump_config_file(data, json_file)

            # Test internal C++ backend JSON serializer works
            _dump_backend_json(data, json_file)
            self.assertTrue(json_file.exists())
            with json_file.open(encoding="utf-8") as f:
                backend_data = json.load(f)
            self.assertEqual(backend_data["workflow"]["mesh_type"], "hexagon")

            # Test reading a .json config via _parse_config_file is rejected
            with self.assertRaises(ValueError):
                _parse_config_file(json_file)

    def test_load_workflow_config_with_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            yaml_file = tmp_path / "test_config.yaml"

            yaml_content = """# Test Config
workflow:
  mesh_type: square
  case_index: 3
  date: "20261104"

resolutions:
  meter: 10000.0

paths:
  workspace_input: ./input_dir
  workspace_output: ./output_dir
  dem: ./elevation.tif
"""
            yaml_file.write_text(yaml_content, encoding="utf-8")

            config_dict = load_workflow_config(yaml_file)
            self.assertEqual(config_dict["sMesh_type"], "square")
            self.assertEqual(config_dict["iMesh_type"], 2)
            self.assertEqual(config_dict["iCase_index"], 3)
            self.assertEqual(config_dict["dResolution_meter"], 10000.0)

            # Verify relative path resolution
            self.assertEqual(
                config_dict["sWorkspace_input"], str((tmp_path / "input_dir").resolve())
            )
            self.assertEqual(
                config_dict["sWorkspace_output"], str((tmp_path / "output_dir").resolve())
            )
            self.assertEqual(
                config_dict["sFilename_dem"], str((tmp_path / "elevation.tif").resolve())
            )

    def test_basin_config_manager(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            basins_yaml = tmp_path / "basins.yaml"

            aBasin = BasinConfigManager.create_multiple_basins(
                basins_yaml, nBasin=2, custom_values={"dAccumulation_threshold": 80000.0}
            )
            self.assertEqual(len(aBasin), 2)
            self.assertTrue(basins_yaml.exists())

            loaded = BasinConfigManager.load_config(basins_yaml)
            self.assertIsInstance(loaded, list)
            self.assertEqual(len(loaded), 2)
            self.assertEqual(loaded[0]["dAccumulation_threshold"], 80000.0)
            self.assertEqual(loaded[0]["lBasinID"], 1)
            self.assertEqual(loaded[1]["lBasinID"], 2)

    def test_backward_compatibility_module_shims(self):
        import pyhexwatershed.configuration.config_manager as cm
        import pyhexwatershed.configuration.path_manager as pm
        import pyhexwatershed.configuration.read_configuration_file as rcf

        self.assertIs(cm.load_configuration, load_configuration)
        self.assertIs(pm.join_project_path, join_project_path)
        self.assertIs(
            rcf.pyhexwatershed_read_configuration_file, pyhexwatershed_read_configuration_file
        )

        self.assertIs(pyhexwatershed.config.load_configuration, load_configuration)
        self.assertIs(pyhexwatershed.configuration.load_configuration, load_configuration)
        self.assertIs(pyhexwatershed.create_workflow, create_workflow)

    def test_load_example_yamls(self):
        # Verify that all converted YAML files parse and compile cleanly
        example_dir = project_root() / "examples"
        susq_dir = example_dir / "susquehanna"

        for yaml_stem in [
            "pyhexwatershed_susquehanna_hexagon",
            "pyhexwatershed_susquehanna_mpas",
            "pyhexwatershed_susquehanna_latlon",
            "pyhexwatershed_susquehanna_square",
        ]:
            yaml_path = susq_dir / f"{yaml_stem}.yaml"
            self.assertTrue(yaml_path.exists(), f"{yaml_path} does not exist")
            cfg = load_workflow_config(yaml_path)
            self.assertIn("sMesh_type", cfg)
            self.assertIn("sWorkspace_output", cfg)
            self.assertIn("dResolution_meter", cfg)

        # Test Huanghe example YAML if present
        huanghe_yaml = example_dir / "huanghe" / "pyhexwatershed_huanghe_mpas.yaml"
        if huanghe_yaml.exists():
            cfg_hh = load_workflow_config(huanghe_yaml)
            self.assertEqual(cfg_hh["sRegion"], "huanghe")
            self.assertEqual(cfg_hh["sMesh_type"], "mpas")
            self.assertEqual(cfg_hh["dResolution_meter"], 3000.0)

    def test_load_configuration_with_overrides(self):
        example_dir = project_root() / "examples"
        susq_hexagon_yaml = example_dir / "susquehanna" / "pyhexwatershed_susquehanna_hexagon.yaml"

        with tempfile.TemporaryDirectory() as tmp_dir:
            case = load_configuration(
                susq_hexagon_yaml,
                workspace_output=tmp_dir,
                resolution_meter=7500.0,
                case_index=9,
            )
            self.assertEqual(case.iCase_index, 9)
            self.assertEqual(case.dResolution_meter, 7500.0)
            self.assertEqual(case.sMesh_type, "hexagon")
            self.assertIsNotNone(case.pPyFlowline)
            self.assertGreater(len(case.aBasin), 0)
            self.assertTrue(
                case.pPyFlowline.aBasin[0].sWorkspace_output_basin.startswith(
                    case.sWorkspace_output_pyflowline
                )
            )
            self.assertTrue(
                case.aBasin[0].sWorkspace_output_basin.startswith(
                    case.sWorkspace_output_hexwatershed
                )
            )

            # Test exporting to YAML (default export_config) and internal backend JSON
            yaml_out = Path(tmp_dir) / "exported_case.yaml"
            case.export_config(yaml_out)
            self.assertTrue(yaml_out.exists())

            # Test internal configuration.json & configuration_basin.json generated for C++ backend
            json_backend = Path(case.sWorkspace_output) / "configuration.json"
            self.assertTrue(json_backend.exists())
            with json_backend.open(encoding="utf-8") as f:
                backend_cfg = json.load(f)
            basin_json = Path(backend_cfg["sFilename_basins"])
            self.assertEqual(basin_json.suffix, ".json")
            self.assertTrue(basin_json.exists())
            with basin_json.open(encoding="utf-8") as f:
                basin_list = json.load(f)
            self.assertGreater(len(basin_list), 0)
            self.assertTrue(
                basin_list[0]["sWorkspace_output_basin"].startswith(
                    case.sWorkspace_output_pyflowline
                )
            )

    def test_create_model_configuration_yaml(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)

            # Test creating sectioned YAML configuration template
            yaml_out = tmp_path / "test_template.yaml"
            cfg_yaml = create_model_configuration(
                yaml_out,
                mesh_type="hexagon",
                case_index=5,
                resolution_meter=10000.0,
                workspace_input=tmp_path / "input",
                workspace_output=tmp_path / "output",
            )
            self.assertTrue(yaml_out.exists())
            self.assertTrue((tmp_path / "test_template_basins.yaml").exists())
            self.assertIn("workflow", cfg_yaml)
            self.assertEqual(cfg_yaml["workflow"]["mesh_type"], "hexagon")
            self.assertEqual(cfg_yaml["resolutions"]["meter"], 10000.0)

            # Test creating flat YAML configuration template with hexwatershed_bin
            flat_yaml_out = tmp_path / "test_template_flat.yaml"
            cfg_flat = create_model_configuration(
                flat_yaml_out,
                mesh_type="mpas",
                case_index=2,
                resolution_meter=2500.0,
                workspace_input=tmp_path / "input",
                workspace_output=tmp_path / "output",
                sectioned=False,
                hexwatershed_bin="/usr/local/bin/hexwatershed",
            )
            self.assertTrue(flat_yaml_out.exists())
            self.assertTrue((tmp_path / "test_template_flat_basins.yaml").exists())
            self.assertEqual(cfg_flat["sMesh_type"], "mpas")
            self.assertEqual(cfg_flat["dResolution_meter"], 2500.0)
            self.assertEqual(cfg_flat["sFilename_hexwatershed_bin"], "/usr/local/bin/hexwatershed")

            # Test creating JSON configuration template is rejected
            with self.assertRaises(ValueError):
                create_model_configuration(tmp_path / "test_template.json")

    def test_hexwatershed_binary_configuration(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            yaml_path = Path(tmp_dir) / "binary_test.yaml"
            yaml_path.write_text(
                """workflow:
  mesh_type: mpas
paths:
  hexwatershed_bin:
    Darwin: /Users/changliao/workspace/cplus/hexwatershed/bin/hexwatershed
    default: /usr/local/bin/hexwatershed
""",
                encoding="utf-8",
            )
            config = load_workflow_config(yaml_path)
            self.assertIn("sFilename_hexwatershed_bin", config)
            if platform.system() == "Darwin":
                self.assertEqual(
                    config["sFilename_hexwatershed_bin"],
                    "/Users/changliao/workspace/cplus/hexwatershed/bin/hexwatershed",
                )
            self.assertEqual(config["iFlag_user_provided_binary"], 1)

    def test_force_watershed_boundary_flag(self):
        spec_dict = {
            "workflow": {"mesh_type": "mpas"},
            "flags": {"force_watershed_boundary": True},
        }
        cfg = compile_workflow(spec_dict)
        self.assertEqual(cfg["iFlag_force_watershed_boundary"], 1)

        case = create_workflow(spec_dict)
        self.assertEqual(case.iFlag_force_watershed_boundary, 1)
        self.assertEqual(case.pPyFlowline.iFlag_force_watershed_boundary, 1)

    def test_run_jigsaw_flag(self):
        # Test compile_workflow with run_jigsaw flag
        spec_dict = {
            "workflow": {"mesh_type": "mpas"},
            "flags": {"run_jigsaw": True},
        }
        cfg = compile_workflow(spec_dict)
        self.assertEqual(cfg["iFlag_run_jigsaw"], 1)

        # Test compile_workflow with explicit iFlag_run_jigsaw
        spec_dict2 = {
            "workflow": {"mesh_type": "mpas"},
            "flags": {"iFlag_run_jigsaw": 1},
        }
        cfg2 = compile_workflow(spec_dict2)
        self.assertEqual(cfg2["iFlag_run_jigsaw"], 1)

        # Test create_workflow propagates flag to both hexwatershedcase and pyflowline
        case = create_workflow(spec_dict)
        self.assertEqual(case.iFlag_run_jigsaw, 1)
        self.assertEqual(case.pPyFlowline.iFlag_run_jigsaw, 1)

        # Test compile_workflow with run_jigsaw: False even when jigsaw block is present
        spec_dict_false = {
            "workflow": {"mesh_type": "mpas"},
            "flags": {"run_jigsaw": False},
            "jigsaw": {"standalone": True},
        }
        cfg_false = compile_workflow(spec_dict_false)
        self.assertEqual(cfg_false["iFlag_run_jigsaw"], 0)

        case_false = create_workflow(spec_dict_false)
        self.assertEqual(case_false.iFlag_run_jigsaw, 0)
        self.assertEqual(case_false.pPyFlowline.iFlag_run_jigsaw, 0)

        # Test huanghe MPAS configuration file if present
        huanghe_yaml = (
            Path(__file__).parent.parent
            / "examples"
            / "huanghe"
            / "pyhexwatershed_huanghe_mpas.yaml"
        )
        if huanghe_yaml.exists():
            config_hh = load_workflow_config(huanghe_yaml)
            self.assertEqual(config_hh.get("iFlag_run_jigsaw"), 1)

        # Test gyirong MPAS configuration file has run_jigsaw flag disabled
        gyirong_yaml = (
            Path(__file__).parent.parent
            / "examples"
            / "gyirong"
            / "pyhexwatershed_gyirong_mpas.yaml"
        )
        if gyirong_yaml.exists():
            config_gy = load_workflow_config(gyirong_yaml)
            self.assertEqual(config_gy.get("iFlag_run_jigsaw"), 0)


if __name__ == "__main__":
    unittest.main()
