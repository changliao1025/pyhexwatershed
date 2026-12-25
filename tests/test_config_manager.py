"""Unit tests for PyHexWatershed unified configuration manager.

Tests path discovery, YAML-only user configuration, internal C++ backend JSON
export, two-tier workflow compilation, cross-platform path mapping, and
absence of removed backward-compatibility aliases and shims.
"""

from __future__ import annotations

import json
import platform
import sys
import tempfile
import unittest
from pathlib import Path

import pyhexwatershed
from pyhexwatershed import config
from pyhexwatershed.config import (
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
from pyhexwatershed.config.config_manager import (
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

        joined = join_project_path("pyhexwatershed", "config")
        self.assertIsInstance(joined, Path)
        self.assertTrue(joined.exists())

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

        self.assertEqual(_select_platform_path("/my/path"), "/my/path")
        self.assertEqual(_select_platform_path(Path("/my/path")), "/my/path")

    def test_workflow_spec_and_compile(self):
        spec = WorkflowSpec(
            case_index=2,
            date="20261104",
            resolutions={
                "accumulation_threshold": 50000.0,
                "breach_threshold": 15.0,
                "missing_value_dem": -9999.0,
            },
            region={"name": "test_domain"},
            flags={"elevation_profile": True, "force_watershed_boundary": True},
            paths={"dem": "./dem.tif", "workspace_output": "./output"},
        )

        compiled = compile_workflow(spec)
        self.assertEqual(compiled["iCase_index"], 2)
        self.assertEqual(compiled["sDate"], "20261104")
        self.assertEqual(compiled["sRegion"], "test_domain")
        self.assertEqual(compiled["dAccumulation_threshold"], 50000.0)
        self.assertEqual(compiled["dBreach_threshold"], 15.0)
        self.assertEqual(compiled["dMissing_value_dem"], -9999.0)
        self.assertEqual(compiled["iFlag_elevation_profile"], 1)
        self.assertEqual(compiled["iFlag_force_watershed_boundary"], 1)
        self.assertEqual(compiled["sFilename_dem"], "./dem.tif")
        self.assertEqual(compiled["sWorkspace_output"], "./output")
        self.assertNotIn("iMesh_type", compiled)
        self.assertNotIn("sMesh_type", compiled)
        self.assertNotIn("dResolution_meter", compiled)
        self.assertNotIn("jigsaw", compiled)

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

            yaml_file = tmp_path / "config.yaml"
            _dump_config_file(data, yaml_file)
            self.assertTrue(yaml_file.exists())
            loaded_yaml = _parse_config_file(yaml_file)
            self.assertEqual(loaded_yaml["workflow"]["mesh_type"], "hexagon")

            json_file = tmp_path / "config.json"
            with self.assertRaises(ValueError):
                _dump_config_file(data, json_file)

            with self.assertRaises(ValueError):
                dump_workflow_config(data, json_file)

            _dump_backend_json(data, json_file)
            self.assertTrue(json_file.exists())
            with json_file.open(encoding="utf-8") as f:
                backend_data = json.load(f)
            self.assertEqual(backend_data["workflow"]["mesh_type"], "hexagon")

            with self.assertRaises(ValueError):
                _parse_config_file(json_file)

    def test_load_workflow_config_with_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            yaml_file = tmp_path / "test_config.yaml"

            yaml_content = """# Test Config
workflow:
  case_index: 3
  date: "20261104"

resolutions:
  breach_threshold: 12.0

paths:
  workspace_input: ./input_dir
  workspace_output: ./output_dir
  dem: ./elevation.tif
"""
            yaml_file.write_text(yaml_content, encoding="utf-8")

            config_dict = load_workflow_config(yaml_file)
            self.assertEqual(config_dict["iCase_index"], 3)
            self.assertEqual(config_dict["dBreach_threshold"], 12.0)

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

    def test_canonical_config_api_and_no_legacy_aliases(self):
        self.assertIs(config.load_configuration, load_configuration)
        self.assertIs(pyhexwatershed.load_configuration, load_configuration)
        self.assertIs(pyhexwatershed.create_workflow, create_workflow)
        self.assertIs(pyhexwatershed.create_configuration, create_configuration)
        self.assertIsNotNone(DEFAULT_BASIN_CONFIG)
        self.assertIsNotNone(DEFAULT_HEXWATERSHED_CONFIG)
        self.assertIsNotNone(HexwatershedConfigManager)
        self.assertTrue(callable(_normalize_basin_dict))
        self.assertTrue(callable(_resolve_config_path))

        self.assertNotIn("pyhexwatershed.configuration", sys.modules)
        for removed in (
            "create_model_configuration",
            "load_pyhexwatershed_config",
            "dump_pyhexwatershed_config",
            "pyhexwatershed_read_configuration_file",
            "pyhexwatershed_read_model_configuration_file",
            "pyhexwatershed_project_root",
            "pyhexwatershed_package_root",
            "path_manager",
            "change_config_key_value",
            "change_config_keys_values",
        ):
            self.assertFalse(hasattr(config, removed), f"Legacy alias remains: {removed}")

    def test_load_example_yamls(self):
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
            self.assertIn("sWorkspace_output", cfg)
            self.assertIn("sFilename_dem", cfg)
            self.assertNotIn("iMesh_type", cfg)
            self.assertNotIn("dResolution_meter", cfg)

        huanghe_yaml = example_dir / "huanghe" / "pyhexwatershed_huanghe_mpas.yaml"
        if huanghe_yaml.exists():
            cfg_hh = load_workflow_config(huanghe_yaml)
            self.assertEqual(cfg_hh["sRegion"], "huanghe")

    def test_load_configuration_with_overrides(self):
        example_dir = project_root() / "examples"
        susq_hexagon_yaml = example_dir / "susquehanna" / "pyhexwatershed_susquehanna_hexagon.yaml"

        with tempfile.TemporaryDirectory() as tmp_dir:
            case = load_configuration(
                susq_hexagon_yaml,
                workspace_output=tmp_dir,
                case_index=9,
            )
            self.assertEqual(case.iCase_index, 9)
            self.assertIsNotNone(case.pPyFlowline)
            self.assertGreater(len(case.aBasin), 0)
            self.assertFalse(hasattr(case, "export_config_to_yaml"))
            self.assertFalse(hasattr(case, "export_config_to_json"))

            yaml_out = Path(tmp_dir) / "exported_case.yaml"
            case.export_config(yaml_out)
            self.assertTrue(yaml_out.exists())

            json_backend = Path(case.sWorkspace_output) / "configuration.json"
            self.assertTrue(json_backend.exists())
            with json_backend.open(encoding="utf-8") as f:
                backend_cfg = json.load(f)
            basin_json = Path(backend_cfg["sFilename_basins"])
            self.assertEqual(basin_json.suffix, ".json")
            self.assertTrue(basin_json.exists())

    def test_create_configuration_yaml(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)

            yaml_out = tmp_path / "test_template.yaml"
            cfg_yaml = create_configuration(
                yaml_out,
                case_index=5,
                workspace_input=tmp_path / "input",
                workspace_output=tmp_path / "output",
            )
            self.assertTrue(yaml_out.exists())
            self.assertTrue((tmp_path / "test_template_basins.yaml").exists())
            self.assertIn("workflow", cfg_yaml)
            self.assertNotIn("mesh_type", cfg_yaml["workflow"])
            self.assertNotIn("meter", cfg_yaml["resolutions"])
            self.assertNotIn("bbox", cfg_yaml.get("region", {}))

            standalone_basins = tmp_path / "standalone_basins.yaml"
            basins = create_basin_configuration(standalone_basins, n_basins=2)
            self.assertEqual(len(basins), 2)
            self.assertTrue(standalone_basins.exists())

            flat_yaml_out = tmp_path / "test_template_flat.yaml"
            cfg_flat = create_configuration(
                flat_yaml_out,
                case_index=2,
                workspace_input=tmp_path / "input",
                workspace_output=tmp_path / "output",
                sectioned=False,
                hexwatershed_bin="/usr/local/bin/hexwatershed",
            )
            self.assertTrue(flat_yaml_out.exists())
            self.assertTrue((tmp_path / "test_template_flat_basins.yaml").exists())
            self.assertEqual(cfg_flat["iCase_index"], 2)
            self.assertEqual(cfg_flat["sFilename_hexwatershed_bin"], "/usr/local/bin/hexwatershed")
            self.assertNotIn("sMesh_type", cfg_flat)
            self.assertNotIn("dResolution_meter", cfg_flat)

            with self.assertRaises(ValueError):
                create_configuration(tmp_path / "test_template.json")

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
            cfg = load_workflow_config(yaml_path)
            self.assertIn("sFilename_hexwatershed_bin", cfg)
            if platform.system() == "Darwin":
                self.assertEqual(
                    cfg["sFilename_hexwatershed_bin"],
                    "/Users/changliao/workspace/cplus/hexwatershed/bin/hexwatershed",
                )
            self.assertEqual(cfg["iFlag_user_provided_binary"], 1)

    def test_force_watershed_boundary_flag(self):
        spec_dict = {
            "workflow": {"case_index": 1},
            "flags": {"force_watershed_boundary": True},
        }
        cfg = compile_workflow(spec_dict)
        self.assertEqual(cfg["iFlag_force_watershed_boundary"], 1)

        case = create_workflow(spec_dict)
        self.assertEqual(case.iFlag_force_watershed_boundary, 1)
        self.assertEqual(case.pPyFlowline.iFlag_force_watershed_boundary, 1)

    def test_jigsaw_and_mesh_keys_not_compiled(self):
        spec_dict = {
            "workflow": {"mesh_type": "mpas"},
            "flags": {"run_jigsaw": True, "create_mesh": True},
            "jigsaw": {"standalone": True},
        }
        cfg = compile_workflow(spec_dict)
        self.assertNotIn("iFlag_run_jigsaw", cfg)
        self.assertNotIn("iFlag_create_mesh", cfg)
        self.assertNotIn("jigsaw", cfg)
        self.assertNotIn("aConfig_jigsaw", cfg)
        self.assertNotIn("sMesh_type", cfg)
        self.assertNotIn("iMesh_type", cfg)

        case = create_workflow(spec_dict)
        self.assertFalse(hasattr(case, "iFlag_run_jigsaw"))
        self.assertFalse(hasattr(case, "pyhexwatershed_export_config"))

    def test_unsupported_extension_and_env_expansion(self):
        import os

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            for ext in (".json", ".toml", ".ini"):
                bad = tmp_path / f"cfg{ext}"
                bad.write_text("{}", encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_workflow_config(bad)
                with self.assertRaises(ValueError):
                    dump_workflow_config({"workflow": {}}, bad)
                with self.assertRaises(ValueError):
                    create_configuration(bad)

            yaml_path = tmp_path / "env_test.yaml"
            os.environ["PYHW_TEST_DIR"] = str(tmp_path)
            try:
                yaml_path.write_text(
                    """workflow:
  mesh_type: mpas
paths:
  workspace_output: $PYHW_TEST_DIR/out_env
""",
                    encoding="utf-8",
                )
                cfg = load_workflow_config(yaml_path)
                self.assertEqual(cfg["sWorkspace_output"], str((tmp_path / "out_env").resolve()))
            finally:
                os.environ.pop("PYHW_TEST_DIR", None)

    def test_flowline_composition_and_override_rules(self):
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            fl_json = tmp_path / "flowline.json"
            fl_json.write_text("{}", encoding="utf-8")
            hw_bad = tmp_path / "hw_bad.yaml"
            hw_bad.write_text(
                f"""workflow:
  model: pyhexwatershed
paths:
  flowline: {fl_json.name}
""",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                load_workflow_config(hw_bad)

            fl_yaml = tmp_path / "pyflowline_test.yaml"
            fl_yaml.write_text("workflow:\n  mesh_type: mpas\n", encoding="utf-8")
            hw_yaml = tmp_path / "pyhexwatershed_test.yaml"
            hw_yaml.write_text(
                f"""workflow:
  model: pyhexwatershed
  region: susquehanna
  case_index: 7
paths:
  workspace_output: ./hw_out
  dem: ./dem.tif
  flowline: {fl_yaml.name}
""",
                encoding="utf-8",
            )
            fake_fl_cfg = {
                "sModel": "pyflowline",
                "sRegion": "other_region",
                "iCase_index": 99,
                "sWorkspace_output": "/should/not/win",
                "sFilename_dem": "/should/not/win/dem.tif",
                "sMesh_type": "mpas",
                "dResolution_meter": 4000.0,
                "nOutlet": 3,
                "iFlag_multiple_outlet": 1,
                "mesh_config": {"sMesh_type": "mpas", "dResolution_meter": 4000.0},
            }
            with patch(
                "pyflowline.config.config_manager.load_workflow_config",
                return_value=fake_fl_cfg,
            ):
                cfg = load_workflow_config(hw_yaml)

            # pyhexwatershed-owned keys preserved
            self.assertEqual(cfg["sModel"], "pyhexwatershed")
            self.assertEqual(cfg["sRegion"], "susquehanna")
            self.assertEqual(cfg["iCase_index"], 7)
            self.assertEqual(cfg["sWorkspace_output"], str((tmp_path / "hw_out").resolve()))
            self.assertEqual(cfg["sFilename_dem"], str((tmp_path / "dem.tif").resolve()))
            # child keys merged when unset in parent
            self.assertEqual(cfg["sMesh_type"], "mpas")
            self.assertEqual(cfg["dResolution_meter"], 4000.0)
            self.assertEqual(cfg["nOutlet"], 3)
            self.assertEqual(cfg["iFlag_multiple_outlet"], 1)
            self.assertEqual(cfg["mesh_config"], fake_fl_cfg["mesh_config"])

    def test_strict_unknown_section_and_kwargs_rejected(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            bad_section_yaml = tmp_path / "bad_section.yaml"
            bad_section_yaml.write_text(
                "workflow:\n  model: pyhexwatershed\ntypo_section:\n  a: 1\n", encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                load_workflow_config(bad_section_yaml)

            good_yaml = tmp_path / "good.yaml"
            good_yaml.write_text("workflow:\n  model: pyhexwatershed\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_configuration(good_yaml, nonexistent_param=123)

            with self.assertRaises(ValueError):
                create_workflow({"workflow": {"model": "pyhexwatershed"}}, nonexistent_param=123)

            with self.assertRaises(ValueError):
                create_configuration(tmp_path / "out.yaml", nonexistent_param=123)

    def test_load_configuration_is_side_effect_free_and_lazy_filenames(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            out_dir = Path(tmp_dir) / "never_created_on_load"
            case = create_workflow(
                {
                    "workflow": {"model": "pyhexwatershed", "case_index": 2, "date": "20261225"},
                    "paths": {"workspace_output": str(out_dir)},
                }
            )
            self.assertFalse(out_dir.exists())
            self.assertFalse(Path(case.sWorkspace_output).exists())
            self.assertFalse(Path(case.sWorkspace_output_hexwatershed).exists())
            self.assertFalse(Path(case.sWorkspace_output_pyflowline).exists())
            # Lazy output filenames follow pPyFlowline.sMesh_type dynamically
            case.pPyFlowline.sMesh_type = "mpas"
            self.assertTrue(case.sFilename_elevation.endswith("mpas_elevation.geojson"))
            self.assertTrue(case.sFilename_flow_direction.endswith("mpas_flow_direction.geojson"))

            # setup() creates directories and writes effective_config.yaml (excluding raw WKT)
            from unittest.mock import patch

            case._effective_config["mesh_config"]["pBoundary_wkt"] = (
                "POLYGON ((" + "0 0," * 500 + "0 0))"
            )
            with patch.object(case.pPyFlowline, "pyflowline_setup", return_value=None):
                case.setup()
            eff_path = Path(case.sWorkspace_output) / "effective_config.yaml"
            self.assertTrue(eff_path.is_file())
            eff_data = _parse_config_file(eff_path)
            self.assertEqual(eff_data["iCase_index"], 2)
            self.assertIn("mesh_config", eff_data)
            self.assertNotIn("pBoundary_wkt", eff_data["mesh_config"])


if __name__ == "__main__":
    unittest.main()
