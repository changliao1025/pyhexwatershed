import os
import platform
import stat
import sys

try:
    import importlib.metadata as importlib_metadata
except ImportError:
    importlib_metadata = None  # type: ignore[assignment]

try:
    import pkg_resources
except ImportError:
    pkg_resources = None  # type: ignore[assignment]
import datetime
import importlib
import importlib.util
import json
import subprocess
from json import JSONEncoder
from pathlib import Path
from shutil import copy2

import numpy as np
from osgeo import gdal, gdalconst, ogr, osr
from pyflowline.classes.basin import pybasin
from pyflowline.classes.pycase import flowlinecase
from pyflowline.classes.timer import pytimer

try:
    from pyearthriver.classes.vertex import pyvertex
except ImportError:
    from pyearth.toolbox.mesh.vertex import pyvertex

from pyhexwatershed.algorithms.auxiliary.export_json_to_geojson_polygon import (
    export_json_to_geojson_polygon,
    export_json_to_geojson_polygon_parallel,
)
from pyhexwatershed.algorithms.auxiliary.export_json_to_geojson_polyline import (
    export_json_to_geojson_polyline,
    export_json_to_geojson_polyline_parallel,
)
from pyhexwatershed.algorithms.auxiliary.merge_cell_to_polygon import merge_cell_to_polygon
from pyhexwatershed.algorithms.auxiliary.merge_stream_edge_to_stream_segment import (
    merge_stream_edge_to_stream_segment,
)

try:
    from pyearth.gis.spatialref import reproject_coordinates, reproject_coordinates_batch
except ImportError:
    print("Warning: Could not import reproject_coordinates from pyearth.gis.spatialref")
    reproject_coordinates = None
    reproject_coordinates_batch = None

from pyearth.gis.gdal.read.raster.gdal_read_raster_file import gdal_read_raster_file

try:
    from pyearth.toolbox.conversion.convert_vector_format import convert_vector_format
except ImportError:
    convert_vector_format = None

from pyearth.toolbox.reader.text_reader_string import text_reader_string

pDate = datetime.datetime.today()
sDate_default = f"{pDate.year:04d}" + f"{pDate.month:02d}" + f"{pDate.day:02d}"


class CaseClassEncoder(JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.float32):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, list):
            pass
        if isinstance(obj, flowlinecase):
            return obj.sWorkspace_output
        return JSONEncoder.default(self, obj)


iFlag_visual = importlib.util.find_spec("cartopy")
if iFlag_visual is not None:
    try:
        from ._visual import _animate, plot
    except (ImportError, ModuleNotFoundError):
        plot = None  # type: ignore[assignment]
        _animate = None  # type: ignore[assignment]
else:
    plot = None  # type: ignore[assignment]
    _animate = None  # type: ignore[assignment]

from ._hpc import _pyhexwatershed_create_hpc_job, _pyhexwatershed_submit_hpc_job


def filter_valid_elevation(data, missing_val=None):
    """
    Filter valid elevation pixels by removing NaNs, infinities,
    specified missing values, and nodata sentinels (-9999.0, <= -9990.0).

    Args:
        data: Array-like or numeric elevation data.
        missing_val: Optional missing value sentinel defined in the raster metadata.

    Returns:
        np.ndarray: 1D array of valid float64 elevation values.
    """
    if data is None or len(data) == 0:
        return np.array([], dtype=np.float64)
    arr = np.asarray(data, dtype=np.float64).ravel()
    mask = ~np.isnan(arr) & ~np.isinf(arr)
    if missing_val is not None:
        try:
            m_val = float(missing_val)
            if not np.isnan(m_val):
                mask = mask & (arr != m_val) & (np.abs(arr - m_val) > 1e-4)
        except (ValueError, TypeError):
            pass
    mask = mask & (arr != -9999.0) & (arr > -9990.0)
    return arr[mask]


_filter_valid_elevation = filter_valid_elevation


class hexwatershedcase:

    iFlag_profile = 0
    iFlag_resample_method = 2
    iFlag_flowline = 1
    iFlag_global = 0
    iFlag_antarctic = 0
    iFlag_multiple_outlet = 0
    iFlag_elevation_profile = 0
    iFlag_stream_burning_topology = 1
    iFlag_create_mesh = 1
    iFlag_mesh_boundary = 0
    iFlag_force_watershed_boundary = 0
    iFlag_endorheic_lake = 0
    iFlag_run_jigsaw = 0
    iFlag_simplification = 0
    iFlag_intersect = 0
    iFlag_merge_reach = 1
    iMesh_type = 4
    iFlag_save_mesh = 0
    iFlag_use_mesh_dem = 0
    iFlag_user_provided_binary = 0
    iFlag_analysis = 0
    iFlag_evaluation = 0
    iFlag_export_individual_watershed = 0
    iFlag_slurm = 0
    nOutlet = 1
    dResolution_degree = 0.0
    dResolution_meter = 0.0
    dThreshold_small_river = 0.0
    dLongitude_left = -180
    dLongitude_right = 180
    dLatitude_bot = -90
    dLatitude_top = 90
    sFilename_dem = ""
    sFilename_model_configuration = ""
    sFilename_mesh = ""
    sFilename_mesh_info = ""
    sFilename_mesh_boundary = ""
    sFilename_jigsaw_mesh_netcdf = ""
    sFilename_jigsaw_configuration = ""
    aConfig_jigsaw = None
    sFilename_flowline_info = ""
    sFilename_basins = ""
    sFilename_hexwatershed_bin = ""
    sFilename_elevation = ""
    sFilename_slope = ""
    sFilename_drainage_area = ""
    sFilename_flow_direction = ""
    sFilename_distance_to_outlet = ""
    sFilename_variable_polyline = ""
    sFilename_variable_polygon = ""
    sFilename_animation_json = ""

    sRegion = ""
    sModel = ""
    sMesh_type = "mpas"
    sCase = ""
    sDate = ""
    sFilename_spatial_reference = ""

    sFilename_hexwatershed_json = ""
    pPyFlowline = None  # the pyflowline object

    sWorkspace_input = ""
    sWorkspace_output_pyflowline = ""
    sWorkspace_output_hexwatershed = ""
    sWorkspace_output_jigsaw = ""
    sWorkspace_model_region = ""  # is this variable used?
    aBasin: list = []

    iFlag_visual = iFlag_visual
    if iFlag_visual is not None:
        _animate = _animate
        plot = plot
    else:
        _animate = None  # type: ignore[assignment]
        plot = None  # type: ignore[assignment]

    # hpc feature
    _pyhexwatershed_create_hpc_job = _pyhexwatershed_create_hpc_job
    _pyhexwatershed_submit_hpc_job = _pyhexwatershed_submit_hpc_job

    def __init__(self, aConfig_in):
        print("HexWatershed compset is being initialized")
        self.sFilename_model_configuration = aConfig_in["sFilename_model_configuration"]

        if "sWorkspace_data" in aConfig_in:
            self.sWorkspace_data = aConfig_in["sWorkspace_data"]

        if "sWorkspace_input" in aConfig_in:
            self.sWorkspace_input = aConfig_in["sWorkspace_input"]

        if "sWorkspace_output" in aConfig_in:
            self.sWorkspace_output = aConfig_in["sWorkspace_output"]

        if "sWorkspace_project" in aConfig_in:
            self.sWorkspace_project = aConfig_in["sWorkspace_project"]

        if "sRegion" in aConfig_in:
            self.sRegion = aConfig_in["sRegion"]

        if "sModel" in aConfig_in:
            self.sModel = aConfig_in["sModel"]

        if "iFlag_resample_method" in aConfig_in:
            self.iFlag_resample_method = int(aConfig_in["iFlag_resample_method"])

        if "iFlag_flowline" in aConfig_in:
            self.iFlag_flowline = int(aConfig_in["iFlag_flowline"])
        else:
            self.iFlag_flowline = 1

        if "iFlag_create_mesh" in aConfig_in:
            self.iFlag_create_mesh = int(aConfig_in["iFlag_create_mesh"])
        else:
            self.iFlag_create_mesh = 1

        if "iFlag_simplification" in aConfig_in:
            self.iFlag_simplification = int(aConfig_in["iFlag_simplification"])
        else:
            self.iFlag_simplification = 1
        if self.iFlag_simplification == 1:
            self.iFlag_flowline = 1

        if "iFlag_intersect" in aConfig_in:
            self.iFlag_intersect = int(aConfig_in["iFlag_intersect"])
        else:
            self.iFlag_intersect = 1

        if "iFlag_global" in aConfig_in:
            self.iFlag_global = int(aConfig_in["iFlag_global"])

        if "iFlag_antarctic" in aConfig_in:
            self.iFlag_antarctic = int(aConfig_in["iFlag_antarctic"])

        if "iFlag_analysis" in aConfig_in:
            self.iFlag_analysis = int(aConfig_in["iFlag_analysis"])

        if "iFlag_evaluation" in aConfig_in:
            self.iFlag_evaluation = int(aConfig_in["iFlag_evaluation"])

        if "iFlag_export_individual_watershed" in aConfig_in:
            self.iFlag_export_individual_watershed = int(
                aConfig_in["iFlag_export_individual_watershed"]
            )

        if "iFlag_multiple_outlet" in aConfig_in:
            self.iFlag_multiple_outlet = int(aConfig_in["iFlag_multiple_outlet"])

        if "iFlag_use_mesh_dem" in aConfig_in:
            self.iFlag_use_mesh_dem = int(aConfig_in["iFlag_use_mesh_dem"])

        if "iFlag_mesh_boundary" in aConfig_in:
            self.iFlag_mesh_boundary = int(aConfig_in["iFlag_mesh_boundary"])
        else:
            self.iFlag_mesh_boundary = 0

        if "iFlag_stream_burning_topology" in aConfig_in:
            self.iFlag_stream_burning_topology = int(aConfig_in["iFlag_stream_burning_topology"])

        if self.iFlag_flowline == 0:
            self.iFlag_stream_burning_topology = 0

        if "iFlag_save_mesh" in aConfig_in:
            self.iFlag_save_mesh = int(aConfig_in["iFlag_save_mesh"])

        if "iFlag_save_elevation" in aConfig_in:
            self.iFlag_save_elevation = int(aConfig_in["iFlag_save_elevation"])

        if "iFlag_elevation_profile" in aConfig_in:
            self.iFlag_elevation_profile = int(aConfig_in["iFlag_elevation_profile"])

        if "iFlag_force_watershed_boundary" in aConfig_in:
            self.iFlag_force_watershed_boundary = int(aConfig_in["iFlag_force_watershed_boundary"])
        else:
            self.iFlag_force_watershed_boundary = 0

        if "iFlag_endorheic_lake" in aConfig_in:
            self.iFlag_endorheic_lake = int(aConfig_in["iFlag_endorheic_lake"])
        else:
            self.iFlag_endorheic_lake = 0

        if "iFlag_run_jigsaw" in aConfig_in:
            self.iFlag_run_jigsaw = int(aConfig_in["iFlag_run_jigsaw"])
        else:
            self.iFlag_run_jigsaw = 0

        if "iFlag_user_provided_binary" in aConfig_in:
            self.iFlag_user_provided_binary = int(aConfig_in["iFlag_user_provided_binary"])
        else:
            self.iFlag_user_provided_binary = 0

        if "nOutlet" in aConfig_in:
            self.nOutlet = int(aConfig_in["nOutlet"])
        else:
            self.nOutlet = 1

        if "dMissing_value_dem" in aConfig_in:
            self.dMissing_value_dem = float(aConfig_in["dMissing_value_dem"])

        if "dBreach_threshold" in aConfig_in:
            self.dBreach_threshold = float(aConfig_in["dBreach_threshold"])

        if "dAccumulation_threshold" in aConfig_in:
            self.dAccumulation_threshold = float(aConfig_in["dAccumulation_threshold"])

        if "sFilename_spatial_reference" in aConfig_in:
            self.sFilename_spatial_reference = aConfig_in["sFilename_spatial_reference"]

        if "sFilename_dem" in aConfig_in:
            self.sFilename_dem = aConfig_in["sFilename_dem"]

        if "sFilename_mesh_netcdf" in aConfig_in:
            self.sFilename_mesh_netcdf = aConfig_in["sFilename_mesh_netcdf"]

        if "sFilename_jigsaw_mesh_netcdf" in aConfig_in:
            self.sFilename_jigsaw_mesh_netcdf = aConfig_in["sFilename_jigsaw_mesh_netcdf"]

        if "sFilename_jigsaw_configuration" in aConfig_in:
            self.sFilename_jigsaw_configuration = aConfig_in["sFilename_jigsaw_configuration"]

        if "aConfig_jigsaw" in aConfig_in:
            self.aConfig_jigsaw = aConfig_in["aConfig_jigsaw"]
        elif "jigsaw" in aConfig_in and isinstance(aConfig_in["jigsaw"], dict):
            self.aConfig_jigsaw = aConfig_in["jigsaw"]

        if "sFilename_mesh_boundary" in aConfig_in:
            self.sFilename_mesh_boundary = aConfig_in["sFilename_mesh_boundary"]

            if self.iFlag_mesh_boundary == 1:
                if not os.path.isfile(self.sFilename_mesh_boundary):
                    print(
                        "The mesh boundary file does not exist, you should update this parameter before running the model!"
                    )
                    # exit()
                pass

        if self.iFlag_user_provided_binary == 1:
            print("The model will use the user provided binary file")
            if "sFilename_hexwatershed_bin" in aConfig_in:
                self.sFilename_hexwatershed_bin = aConfig_in["sFilename_hexwatershed_bin"]
                # check file exist
                if not os.path.exists(self.sFilename_hexwatershed_bin):
                    print(
                        "The user provided binary file does not exist. The model will use the default binary file"
                    )
                    self.iFlag_user_provided_binary = 0
                    pass
                else:
                    print(self.sFilename_hexwatershed_bin)

            else:
                print("The binray file is not provided. The model will use the default binary file")
                self.iFlag_user_provided_binary = 0
                pass
        else:
            print("The model will use the default binary file")
            pass

        if "iCase_index" in aConfig_in:
            iCase_index = int(aConfig_in["iCase_index"])
        else:
            iCase_index = 1

        if "iResolution_index" in aConfig_in:
            self.iResolution_index = int(aConfig_in["iResolution_index"])
        else:
            self.iResolution_index = 10

        if "sDggrid_type" in aConfig_in:
            self.sDggrid_type = aConfig_in["sDggrid_type"]
        else:
            self.sDggrid_type = "ISEA3H"

        sDate = aConfig_in["sDate"]
        if sDate is not None:
            self.sDate = sDate
        else:
            self.sDate = sDate_default

        sCase_index = f"{iCase_index:03d}"
        self.iCase_index = iCase_index
        sCase = self.sModel + self.sDate + sCase_index
        self.sCase = sCase

        sPath = str(Path(self.sWorkspace_output) / sCase)
        self.sWorkspace_output = sPath
        try:
            Path(sPath).mkdir(parents=True, exist_ok=True)
        except Exception as e:
            print(f"Failed to create directory {sPath} due to error: {e}")
            print("You should provide a valid path to create the output directory")
            return
        else:
            print(f"Directory {sPath} created successfully")

        if "sMesh_type" in aConfig_in:
            self.sMesh_type = aConfig_in["sMesh_type"]
        else:
            self.sMesh_type = "hexagon"

        sMesh_type = self.sMesh_type
        if sMesh_type == "hexagon":  # hexagon
            self.iMesh_type = 1
        else:
            if sMesh_type == "square":  # square
                self.iMesh_type = 2
            else:
                if sMesh_type == "latlon":  # latlon
                    self.iMesh_type = 3
                else:
                    if sMesh_type == "mpas":  # mpas
                        self.iMesh_type = 4
                    else:
                        if sMesh_type == "dggrid":  # tin
                            self.iMesh_type = 5
                        else:
                            if sMesh_type == "tin":  # tin
                                self.iMesh_type = 6
                                pass
                            print("Unsupported mesh type?")

        if "dResolution_degree" in aConfig_in:
            self.dResolution_degree = float(aConfig_in["dResolution_degree"])

        if "dResolution_meter" in aConfig_in:
            self.dResolution_meter = float(aConfig_in["dResolution_meter"])
        else:
            print("Please specify resolution.")

        if "dLongitude_left" in aConfig_in:
            self.dLongitude_left = float(aConfig_in["dLongitude_left"])

        if "dLongitude_right" in aConfig_in:
            self.dLongitude_right = float(aConfig_in["dLongitude_right"])

        if "dLatitude_bot" in aConfig_in:
            self.dLatitude_bot = float(aConfig_in["dLatitude_bot"])

        if "dLatitude_top" in aConfig_in:
            self.dLatitude_top = float(aConfig_in["dLatitude_top"])

        if "sJob" in aConfig_in:
            self.sJob = aConfig_in["sJob"]

        if "sFilename_basins" in aConfig_in:
            self.sFilename_basins = aConfig_in["sFilename_basins"]
        else:
            self.sFilename_basins = ""

        sPath = str(Path(self.sWorkspace_output) / "hexwatershed")
        self.sWorkspace_output_hexwatershed = sPath
        Path(sPath).mkdir(parents=True, exist_ok=True)

        sPath = str(Path(self.sWorkspace_output) / "pyflowline")
        self.sWorkspace_output_pyflowline = sPath
        Path(sPath).mkdir(parents=True, exist_ok=True)

        sPath = str(Path(self.sWorkspace_output) / "jigsaw")
        self.sWorkspace_output_jigsaw = sPath

        self.sFilename_mesh = os.path.join(
            str(Path(self.sWorkspace_output_pyflowline)), sMesh_type + ".geojson"
        )
        self.sFilename_mesh_info = os.path.join(
            str(Path(self.sWorkspace_output_pyflowline)), sMesh_type + "_mesh_info.json"
        )
        self.sFilename_hexwatershed_json = os.path.join(
            str(Path(self.sWorkspace_output_hexwatershed)), "hexwatershed.json"
        )

        # individual output variables
        self.sFilename_elevation = os.path.join(
            str(Path(self.sWorkspace_output_hexwatershed)), sMesh_type + "_elevation.geojson"
        )
        self.sFilename_slope = os.path.join(
            str(Path(self.sWorkspace_output_hexwatershed)), sMesh_type + "_slope.geojson"
        )
        self.sFilename_drainage_area = os.path.join(
            str(Path(self.sWorkspace_output_hexwatershed)), sMesh_type + "_drainage_area.geojson"
        )
        self.sFilename_flow_direction = os.path.join(
            str(Path(self.sWorkspace_output_hexwatershed)), sMesh_type + "_flow_direction.geojson"
        )
        self.sFilename_distance_to_outlet = os.path.join(
            str(Path(self.sWorkspace_output_hexwatershed)),
            sMesh_type + "_distance_to_outlet.geojson",
        )

        self.sFilename_variable_polyline = os.path.join(
            str(Path(self.sWorkspace_output_hexwatershed)),
            sMesh_type + "_variable_polyline.geojson",
        )
        self.sFilename_variable_polygon = os.path.join(
            str(Path(self.sWorkspace_output_hexwatershed)), sMesh_type + "_variable_polygon.geojson"
        )

        self.sFilename_animation_json = os.path.join(
            str(Path(self.sWorkspace_output_hexwatershed)), "animation.json"
        )
        return

    def tojson(self):
        aSkip = ["aBasin"]
        obj = self.__dict__.copy()
        for sKey in aSkip:
            obj.pop(sKey, None)
            pass

        sJson = json.dumps(obj, sort_keys=True, indent=4, ensure_ascii=True, cls=CaseClassEncoder)

        return sJson

    def _export_backend_json(self, sFilename_out=None):
        """Internal helper: write runtime configuration.json and configuration_basin.json for C++."""
        from pyhexwatershed.config.config_manager import _dump_backend_json

        # Serialize pyflowline's basin objects directly to JSON for the HexWatershed C++ binary,
        # decoupling C++ backend JSON generation from pyflowline's YAML-only config API.
        sFilename_basins_json = os.path.join(self.sWorkspace_output, "configuration_basin.json")
        basins_src = getattr(self.pPyFlowline, "aBasin", None) or self.aBasin
        basin_dicts = [json.loads(pBasin.tojson()) for pBasin in basins_src]
        _dump_backend_json(basin_dicts, Path(sFilename_basins_json))

        aSkip = [
            "aBasin",
            "aFlowline_simplified",
            "aFlowline_conceptual",
            "aCellID_outlet",
            "aCell",
            "pPyFlowline",
        ]
        obj_backend = self.__dict__.copy()
        for sKey in aSkip:
            obj_backend.pop(sKey, None)
        obj_backend["sFilename_basins"] = sFilename_basins_json

        sFilename_json_backend = (
            sFilename_out
            if sFilename_out is not None
            else os.path.join(self.sWorkspace_output, "configuration.json")
        )
        obj_backend["sFilename_model_configuration"] = sFilename_json_backend

        _dump_backend_json(obj_backend, Path(sFilename_json_backend))
        return sFilename_json_backend

    def pyhexwatershed_export_config(self, sFilename_out=None):
        """Export the model configuration to YAML and refresh backend configuration.json."""
        if hasattr(self.pPyFlowline, "pyflowline_export_basin_config"):
            self.pPyFlowline.pyflowline_export_basin_config()

        self.sFilename_basins = getattr(self.pPyFlowline, "sFilename_basins", self.sFilename_basins)
        self.sFilename_model_configuration = os.path.join(
            self.sWorkspace_output, "configuration.yaml"
        )

        sFilename_configuration = (
            sFilename_out if sFilename_out is not None else self.sFilename_model_configuration
        )

        aSkip = [
            "aBasin",
            "aFlowline_simplified",
            "aFlowline_conceptual",
            "aCellID_outlet",
            "aCell",
            "pPyFlowline",
        ]

        obj = self.__dict__.copy()
        for sKey in aSkip:
            obj.pop(sKey, None)

        from pyhexwatershed.config.config_manager import _dump_config_file

        _dump_config_file(obj, Path(sFilename_configuration))

        # Always ensure configuration.json exists in sWorkspace_output for the C++ backend
        self._export_backend_json()

        if sFilename_out is not None and sFilename_out != self.sFilename_model_configuration:
            try:
                copy2(sFilename_configuration, self.sFilename_model_configuration)
            except Exception:
                pass

        return

    def pyhexwatershed_setup(self):
        print("Started setting up model")
        ptimer = pytimer()
        ptimer.start()
        # setup the pyflowline
        self.pPyFlowline.pyflowline_setup()
        # setup the hexwatershed
        system = platform.system()
        iFlag_found_binary = 0
        # if user provided the binary, then use the user provided binary
        if self.iFlag_user_provided_binary == 1:
            sFilename_executable = "hexwatershed"
            # copy the binary
            iFlag_found_binary = 1
            sFilename_new = os.path.join(
                str(Path(self.sWorkspace_output_hexwatershed)), sFilename_executable
            )
            copy2(self.sFilename_hexwatershed_bin, sFilename_new)
            os.chmod(sFilename_new, stat.S_IRWXU)
            pass
        else:
            if system == "Windows":
                sFilename_executable = "hexwatershed.exe"
            else:
                sFilename_executable = "hexwatershed"

            # search for system wide binary in the system path
            for folder in os.environ["PATH"].split(os.pathsep):
                sFilename_hexwatershed_bin = os.path.join(folder, sFilename_executable)
                if os.path.isfile(sFilename_hexwatershed_bin):
                    print("Found binary at:", sFilename_hexwatershed_bin)
                    iFlag_found_binary = 1
                    break
            else:
                print("Binary not found in system path.")
            if iFlag_found_binary == 1:
                sFilename_new = os.path.join(
                    str(Path(self.sWorkspace_output_hexwatershed)), sFilename_executable
                )
                copy2(sFilename_hexwatershed_bin, sFilename_new)
                os.chmod(sFilename_new, stat.S_IRWXU)
                pass
            else:
                sFilename_hexwatershed_bin = None
                if importlib_metadata is not None:
                    try:
                        dist_files = importlib_metadata.files("hexwatershed")
                        if dist_files:
                            for file in dist_files:
                                if file.name == sFilename_executable:
                                    sFilename_hexwatershed_bin = str(file.locate())
                                    break
                    except Exception:
                        pass
                if sFilename_hexwatershed_bin is None and pkg_resources is not None:
                    try:
                        distribution = pkg_resources.get_distribution("hexwatershed")
                        sPath_installation = distribution.location
                        sFilename_hexwatershed_bin = os.path.join(
                            str(Path(sPath_installation + "/pyhexwatershed/_bin/")),
                            sFilename_executable,
                        )
                    except Exception:
                        pass
                if sFilename_hexwatershed_bin is not None and os.path.isfile(
                    sFilename_hexwatershed_bin
                ):
                    iFlag_found_binary = 1
                    # copy the binary file
                    sFilename_new = os.path.join(
                        str(Path(self.sWorkspace_output_hexwatershed)), sFilename_executable
                    )
                    copy2(sFilename_hexwatershed_bin, sFilename_new)
                    os.chmod(sFilename_new, stat.S_IRWXU)
                else:
                    iFlag_found_binary = 0

        ptimer.stop()
        sys.stdout.flush()
        return

    def pyhexwatershed_run_pyflowline(self):
        """
        Run the pyflowline submodel

        Returns:
            _type_: _description_
        """
        ptimer = pytimer()
        print("Started running pyflowline")
        ptimer.start()
        aCell_out = self.pPyFlowline.pyflowline_run()
        if (
            hasattr(self.pPyFlowline, "sFilename_mpas_mesh_netcdf")
            and self.pPyFlowline.sFilename_mpas_mesh_netcdf
        ):
            self.sFilename_mesh_netcdf = self.pPyFlowline.sFilename_mpas_mesh_netcdf
        ptimer.stop()
        sys.stdout.flush()
        return aCell_out

    def pyhexwatershed_run_hexwatershed(self):
        """
        Run the hexwatershed model
        """
        print("Started running hexwatershed")
        ptimer = pytimer()
        ptimer.start()
        system = platform.system()
        if platform.system() == "Windows":
            print("Running on a Windows system")
            # run the model using bash
            self.generate_bash_script()
            os.chdir(self.sWorkspace_output_hexwatershed)
            sCommand = "./run_hexwatershed.bat"
            # print(sCommand)
            sys.stdout.flush()
            p = subprocess.Popen(sCommand, shell=True)
            p.wait()
        elif system == "Linux":
            print("Running on a Unix-based system")
            # run the model using bash
            self.pyhexwatershed_generate_bash_script()
            os.chdir(self.sWorkspace_output_hexwatershed)
            sCommand = "./run_hexwatershed.sh"
            # print(sCommand)
            sys.stdout.flush()
            p = subprocess.Popen(sCommand, shell=True)
            p.wait()
        elif system == "Darwin":
            print("Running on a Unix-based system")
            # run the model using bash
            self.pyhexwatershed_generate_bash_script()
            os.chdir(self.sWorkspace_output_hexwatershed)
            sCommand = "./run_hexwatershed.sh"
            # print(sCommand)
            sys.stdout.flush()
            p = subprocess.Popen(sCommand, shell=True)
            p.wait()
        else:
            print("Unknown operating system")
            pass

        sys.stdout.flush()
        ptimer.stop()
        return

    def pyhexwatershed_assign_elevation_to_cells(
        self, dMissing_value_in=None, sFilename_preprocessed=None, sField_name_in="elevation"
    ):
        """When there is no elevation in the meshm, a DEM file is
        used to assign elevation for each mesh cell.
        However, it is posselbe that a cell has no elevation because it is
        not cover by the DEM raster file.
        In this case, the cell is removed from the mesh.
        P.S. because of the removal, the outlet ID may be changed.

        Returns:
            _type_: _description_
        """
        print("Started assigning elevation")
        ptimer = pytimer()
        ptimer.start()

        if sFilename_preprocessed is not None and os.path.exists(sFilename_preprocessed):
            print(f"File {sFilename_preprocessed} exists")
            sField_name = sField_name_in if sField_name_in is not None else "elevation"
            aCell_in = self.pPyFlowline.aCell
            pDataset_vector = ogr.Open(sFilename_preprocessed, gdal.GA_ReadOnly)
            pLayer_vector = pDataset_vector.GetLayer(0)
            aElevation = {}
            aElevation_profile0 = {}
            try:
                for feature in pLayer_vector:
                    lCellID = int(feature.GetField("cellid"))
                    dummy = feature.GetField(sField_name)
                    dElevation = -9999.0 if dummy is None else float(dummy)
                    aElevation[lCellID] = dElevation
                    if self.iFlag_elevation_profile == 1:
                        dummy_p0 = feature.GetField("elevation_profile0")
                        if dummy_p0 is None:
                            dummy_p0 = feature.GetField("dElevation_profile0")
                        if dummy_p0 is not None:
                            aElevation_profile0[lCellID] = float(dummy_p0)
            except Exception as e:
                print(f"Error reading elevation from {sFilename_preprocessed}: {e}")

            pDataset_vector = None
            for idx, pCell in enumerate(aCell_in):
                if pCell.lCellID in aElevation:
                    dElev = aElevation[pCell.lCellID]
                    pCell.dElevation_mean = dElev
                    pCell.dz = dElev
                    if self.iFlag_elevation_profile == 1:
                        pCell.dElevation_profile0 = aElevation_profile0.get(pCell.lCellID, dElev)
                        pCell.aElevation_profile = [pCell.dElevation_profile0] * 10
                else:
                    pCell.dElevation_mean = -9999.0
                    if self.iFlag_elevation_profile == 1:
                        pCell.dElevation_profile0 = -9999.0
                        pCell.aElevation_profile = [-9999.0] * 10

            self._condition_lake_elevation(dMissing_value_in)
            print(f"Finished assigning preprocessed elevation in {ptimer.stop():.2f} seconds")
            return

        iFlag_resample_method = self.iFlag_resample_method
        sFilename_dem_in = self.sFilename_dem
        aCell_in = self.pPyFlowline.aCell

        ncell = len(aCell_in)
        pDriver_shapefile = ogr.GetDriverByName("ESRI Shapefile")
        pDriver_json = ogr.GetDriverByName("GeoJSON")
        pDriver_memory = gdal.GetDriverByName("MEM")
        sFilename_shapefile_cut = "/vsimem/tmp_polygon.shp"
        pSrs = osr.SpatialReference()
        pSrs.ImportFromEPSG(4326)  # WGS84 lat/lon
        pDataset_elevation = gdal.Open(sFilename_dem_in, gdal.GA_ReadOnly)
        dummy = gdal_read_raster_file(sFilename_dem_in)

        aDem_in = dummy["dataOut"]
        dPixelWidth = dummy["pixelWidth"]
        pPixelHeight = dummy["pixelHeight"]
        dOriginX = dummy["originX"]
        dOriginY = dummy["originY"]
        nrow = dummy["nrow"]
        ncolumn = dummy["ncolumn"]
        if dMissing_value_in is not None:
            dMissing_value = dMissing_value_in
        else:
            dMissing_value = dummy["missingValue"]
        # pGeotransform = dummy['geotransform']
        pProjection = dummy["projection"]
        pSpatialRef_target = dummy.get("spatial_reference") or dummy.get("spatialReference")
        if pSpatialRef_target is None:
            pSpatialRef_target = osr.SpatialReference()
            if pProjection:
                pSpatialRef_target.ImportFromWkt(pProjection)
            else:
                pSpatialRef_target.ImportFromEPSG(4326)
        # transform = osr.CoordinateTransformation(pSrs, pSpatialRef_target)
        # get raster extent
        dX_left = dOriginX
        dX_right = dOriginX + ncolumn * dPixelWidth
        dY_top = dOriginY
        dY_bot = dOriginY + nrow * pPixelHeight
        aCell_dict = dict()
        lCellIndex = 0

        if iFlag_resample_method == 2:
            # Method 2: Polygon-based zonal extraction.
            # Try batch raster extraction via URaster first (much faster).
            use_uraster = False
            raw_extracted = None
            sFilename_mesh = getattr(self.pPyFlowline, "sFilename_mesh", self.sFilename_mesh)
            if not os.path.exists(sFilename_mesh) and os.path.exists(self.sFilename_mesh):
                sFilename_mesh = self.sFilename_mesh

            if os.path.exists(sFilename_mesh):
                try:
                    from uraster import URaster

                    pRaster = URaster(
                        {
                            "sFilename_source_mesh": sFilename_mesh,
                            "aFilename_source_raster": [sFilename_dem_in],
                            "sField_unique_id": "cellid",
                        }
                    )
                    raw_extracted = pRaster.extract_raster_data()
                    if raw_extracted and len(raw_extracted) > 0:
                        use_uraster = True
                except Exception as e:
                    print(f"URaster extraction unavailable ({e}), falling back to GDAL warp.")
                    use_uraster = False

            fracs = (np.arange(10, dtype=np.float64) + 1.0) / 10.0

            if use_uraster and raw_extracted is not None:
                for pCell in aCell_in:
                    pixels = raw_extracted.get(pCell.lCellID)
                    if pixels is None:
                        pixels = raw_extracted.get(str(pCell.lCellID))
                    if pixels is None:
                        pixels = raw_extracted.get(int(pCell.lCellID))
                    valid_pixels = _filter_valid_elevation(pixels, dMissing_value)

                    if len(valid_pixels) > 0:
                        dElevation = float(np.mean(valid_pixels))
                        pCell.dElevation_mean = dElevation
                        pCell.dz = dElevation
                        if self.iFlag_elevation_profile == 1:
                            aProfile = [float(x) for x in np.quantile(valid_pixels, fracs)]
                            pCell.aElevation_profile = aProfile
                            pCell.dElevation_profile0 = float(aProfile[0])
                        aCell_dict[pCell.lCellID] = lCellIndex
                        lCellIndex += 1
                    else:
                        pCell.dElevation_mean = -9999.0
                        if self.iFlag_elevation_profile == 1:
                            pCell.dElevation_profile0 = -9999.0
                            pCell.aElevation_profile = [-9999.0] * 10
            else:
                # Fallback to per-cell GDAL warp clipping
                for pCell in aCell_in:
                    nVertex = pCell.nVertex
                    ring = ogr.Geometry(ogr.wkbLinearRing)
                    aX = list()
                    aY = list()
                    for j in range(nVertex):
                        aX.append(pCell.aVertex[j].dLongitude_degree)
                        aY.append(pCell.aVertex[j].dLatitude_degree)
                    aX.append(pCell.aVertex[0].dLongitude_degree)
                    aY.append(pCell.aVertex[0].dLatitude_degree)
                    aX_out, aY_out = reproject_coordinates_batch(aX, aY, pSrs, pSpatialRef_target)
                    for j in range(nVertex + 1):
                        x1 = aX_out[j]
                        y1 = aY_out[j]
                        ring.AddPoint(x1, y1)

                    pPolygon = ogr.Geometry(ogr.wkbPolygon)
                    pPolygon.AddGeometry(ring)
                    if os.path.exists(sFilename_shapefile_cut):
                        os.remove(sFilename_shapefile_cut)

                    pDataset3 = pDriver_shapefile.CreateDataSource(sFilename_shapefile_cut)
                    pLayerOut3 = pDataset3.CreateLayer("cell", pSpatialRef_target, ogr.wkbPolygon)
                    pLayerDefn3 = pLayerOut3.GetLayerDefn()
                    pFeatureOut3 = ogr.Feature(pLayerDefn3)
                    pFeatureOut3.SetGeometry(pPolygon)
                    pLayerOut3.CreateFeature(pFeatureOut3)
                    pDataset3.FlushCache()

                    minX, maxX, minY, maxY = pPolygon.GetEnvelope()
                    iNewWidth = int((maxX - minX) / abs(dPixelWidth))
                    iNewHeigh = int((maxY - minY) / abs(dPixelWidth))
                    newGeoTransform = (minX, dPixelWidth, 0, maxY, 0, -dPixelWidth)

                    if minX > dX_right or maxX < dX_left or minY > dY_top or maxY < dY_bot:
                        continue
                    else:
                        pDataset_clip = pDriver_memory.Create(
                            "", iNewWidth, iNewHeigh, 1, gdalconst.GDT_Float32
                        )
                        pDataset_clip.SetGeoTransform(newGeoTransform)
                        pDataset_clip.SetProjection(pProjection)
                        pWrapOption = gdal.WarpOptions(
                            cropToCutline=True,
                            cutlineDSName=sFilename_shapefile_cut,
                            width=iNewWidth,
                            height=iNewHeigh,
                            dstSRS=pProjection,
                            format="MEM",
                        )
                        pDataset_clip = gdal.Warp("", pDataset_elevation, options=pWrapOption)
                        pBand = pDataset_clip.GetRasterBand(1)
                        aData_out = pBand.ReadAsArray(0, 0, iNewWidth, iNewHeigh)
                        aElevation = _filter_valid_elevation(aData_out, dMissing_value)
                        if len(aElevation) > 0:
                            dElevation = float(np.mean(aElevation))
                            pCell.dElevation_mean = dElevation
                            pCell.dz = dElevation
                            if self.iFlag_elevation_profile == 1:
                                aProfile = [float(x) for x in np.quantile(aElevation, fracs)]
                                pCell.aElevation_profile = aProfile
                                pCell.dElevation_profile0 = float(aProfile[0])
                            aCell_dict[pCell.lCellID] = lCellIndex
                            lCellIndex += 1
                        else:
                            pCell.dElevation_mean = -9999.0
                            if self.iFlag_elevation_profile == 1:
                                pCell.dElevation_profile0 = -9999.0
                                pCell.aElevation_profile = [-9999.0] * 10
        elif iFlag_resample_method == 1:
            # Method 1: Nearest neighbor center point sampling
            for pCell in aCell_in:
                dX_out, dY_out = reproject_coordinates(
                    pCell.dLongitude_center_degree,
                    pCell.dLatitude_center_degree,
                    pSrs,
                    pSpatialRef_target,
                )
                lColumn_index = int((dX_out - dX_left) / dPixelWidth)
                lRow_index = int((dY_top - dY_out) / dPixelWidth)

                if (
                    lColumn_index >= ncolumn
                    or lColumn_index < 0
                    or lRow_index >= nrow
                    or lRow_index < 0
                ):
                    continue
                else:
                    dElevation = aDem_in[lRow_index, lColumn_index]
                    valid_arr = _filter_valid_elevation([dElevation], dMissing_value)
                    if len(valid_arr) > 0:
                        dElev = float(valid_arr[0])
                        pCell.dElevation_mean = dElev
                        pCell.dz = dElev
                        if self.iFlag_elevation_profile == 1:
                            pCell.dElevation_profile0 = dElev
                            pCell.aElevation_profile = [dElev] * 10
                        aCell_dict[pCell.lCellID] = lCellIndex
                        lCellIndex += 1
                    else:
                        pCell.dElevation_mean = -9999.0
                        if self.iFlag_elevation_profile == 1:
                            pCell.dElevation_profile0 = -9999.0
                            pCell.aElevation_profile = [-9999.0] * 10
        else:
            # other resampling method
            pass

        # update neighbor because not all cells have elevation now

        aCell_out = list()
        # if a cell has no elevation and was removed earlier,
        # it should be removed from the land neighbor list
        # but the distance list remained the same.
        for pCell in aCell_in:
            if pCell.lCellID in aCell_dict:
                aNeighbor_land = pCell.aNeighbor_land
                aNeighbor_new = [neighbor for neighbor in aNeighbor_land if neighbor in aCell_dict]
                pCell.aNeighbor_land = aNeighbor_new
                pCell.nNeighbor_land = len(aNeighbor_new)
                aCell_out.append(pCell)

        # update the cell information
        self.pPyFlowline.aCell = aCell_out
        self._condition_lake_elevation(dMissing_value)
        ptimer.stop()
        sys.stdout.flush()
        return aCell_out

    def _condition_lake_elevation(self, dMissing_value_in=None):
        """Enforce uniform minimum elevation Z_lake across all cells of each endorheic lake."""
        if getattr(self, "iFlag_endorheic_lake", 0) != 1:
            return

        dMissing = -9999.0 if dMissing_value_in is None else float(dMissing_value_in)
        lake_groups: dict[int, list] = {}
        for pCell in self.pPyFlowline.aCell:
            if getattr(pCell, "iFlag_lake", 0) == 1:
                lLakeID = int(getattr(pCell, "lLakeID", -1))
                lake_groups.setdefault(lLakeID, []).append(pCell)

        for lLakeID, cells in lake_groups.items():
            valid_elevs = [
                float(c.dElevation_mean)
                for c in cells
                if getattr(c, "dElevation_mean", None) is not None
                and float(c.dElevation_mean) > dMissing
            ]
            if not valid_elevs:
                continue

            z_lake = min(valid_elevs)
            for c in cells:
                c.dElevation_mean = z_lake
                c.dz = z_lake
                if self.iFlag_elevation_profile == 1:
                    c.dElevation_profile0 = z_lake
                    n_prof = (
                        len(c.aElevation_profile)
                        if isinstance(getattr(c, "aElevation_profile", None), list)
                        and len(c.aElevation_profile) > 0
                        else 10
                    )
                    c.aElevation_profile = [z_lake] * n_prof

            print(
                f"Lake {lLakeID}: conditioned {len(cells)} cells to uniform elevation {z_lake:.3f}"
            )

    def pyhexwatershed_update_outlet(self, aCell_origin):
        """update the outlet location if the outlet is not in the mesh anymore
        Because the original mesh does not have elevation information, it must remain unchanged.


        Args:
            aCell_origin (_type_): The original mesh cells produced by pyflowline

        Returns:
            _type_: _description_
        """
        # after the elevation assignment, it is possible that the outlet has no elevation
        print("Started updating outlet")
        ptimer = pytimer()
        ptimer.start()
        aCell_elevation = self.pPyFlowline.aCell
        aCell_remove = list()

        def search_upstream(lCellID_in):
            for pCell_temp in aCell_origin:
                if pCell_temp.lCellID_downstream_burned == lCellID_in:
                    aCell_remove.append(lCellID_in)
                    return pCell_temp.lCellID

        for iBasin in range(len(self.pPyFlowline.aBasin)):
            pBasin = self.pPyFlowline.aBasin[iBasin]
            lCellID_outlet = pBasin.lCellID_outlet
            iFlag_error = 0
            for pCell_temp in aCell_origin:
                if pCell_temp.lCellID == lCellID_outlet:
                    if pCell_temp.dElevation_mean == -9999:
                        iFlag_error = 1
                        break

            if iFlag_error == 1:
                iFlag_found = 0
                lCellID_current = lCellID_outlet
                while iFlag_found == 0:
                    lOutletID_next = search_upstream(lCellID_current)
                    for pCell_temp in self.pPyFlowline.aCell:
                        if pCell_temp.lCellID == lOutletID_next:
                            if pCell_temp.dElevation_mean != -9999:
                                iFlag_found = 1
                                pCell_temp.lCellID_downstream_burned = -1
                                break

                    lCellID_current = lOutletID_next

                self.pPyFlowline.aBasin[iBasin].lCellID_outlet = lOutletID_next
            else:
                # there is no issue with it
                pass

            pass

        if len(aCell_remove) > 0:
            for pCell in aCell_elevation:
                lCellID = pCell.lCellID
                if lCellID in aCell_remove:
                    aCell_elevation.remove(pCell)

            # we may print the removed info for debug purpose
            for lCellID in aCell_remove:
                print("Cell removed:", lCellID)

        ptimer.stop()

        self.pPyFlowline.aCell = aCell_elevation
        sys.stdout.flush()
        return

    def pyhexwatershed_generate_bash_script(self):
        sName = "configuration.json"
        sFilename_configuration = os.path.join(self.sWorkspace_output, sName)
        if not os.path.exists(sFilename_configuration):
            self._export_backend_json()
        os.chdir(self.sWorkspace_output_hexwatershed)
        # determine the system platform
        # Determine the appropriate executable name for the platform
        system = platform.system()
        if platform.system() == "Windows":
            sFilename_executable = "hexwatershed.exe"
            iFlag_unix = 0
        else:
            sFilename_executable = "./hexwatershed"

        if system == "Windows":
            # execute binary on Windows
            iFlag_unix = 0
        elif system == "Linux":
            # execute binary on Linux
            iFlag_unix = 1
        elif system == "Darwin":
            # execute binary on macOS
            iFlag_unix = 1
        else:
            # unsupported operating system
            print("Unsupported operating system: " + system)
            print("Please reach out to the developers for assistance.")

        # generate the bash/batch script
        if iFlag_unix == 1:
            sFilename_bash = os.path.join(
                str(Path(self.sWorkspace_output_hexwatershed)), "run_hexwatershed.sh"
            )
            ofs = open(sFilename_bash, "w")
            sLine = "#!/bin/bash\n"
            ofs.write(sLine)
            sLine = "cd " + self.sWorkspace_output_hexwatershed + "\n"
            ofs.write(sLine)
            sLine = sFilename_executable + " " + sFilename_configuration + "\n"
            ofs.write(sLine)
            ofs.close()
            os.chmod(sFilename_bash, stat.S_IRWXU)
        else:
            sFilename_bash = os.path.join(
                str(Path(self.sWorkspace_output_hexwatershed)), "run_hexwatershed.bat"
            )
            ofs = open(sFilename_bash, "w")
            sLine = "cd " + self.sWorkspace_output_hexwatershed + "\n"
            ofs.write(sLine)
            sLine = sFilename_executable + " " + sFilename_configuration + "\n"
            ofs.write(sLine)
            ofs.close()
            os.chmod(sFilename_bash, stat.S_IRWXU)
        return

    def pyhexwatershed_postrun(self):
        if self.iFlag_global == 1:
            pass
        else:
            if self.iFlag_flowline != 1:  # pure dem-based simulation
                self.pyhexwatershed_retrieve_domain_characteristics()
                self.aBasin.clear()
                for iBasin in range(1, self.nOutlet + 1):
                    sBasin = f"{iBasin:08d}"
                    dummy_basin = {
                        "sWorkspace_output_basin": str(
                            Path(self.sWorkspace_output_hexwatershed) / sBasin
                        )
                    }
                    pBasin = pybasin(dummy_basin)
                    self.aBasin.append(pBasin)
        return

    def pyhexwatershed_retrieve_domain_characteristics(self):
        """Read the number of outlets (nOutlet) from domain characteristics file."""
        sFilename_domain_characteristics = os.path.join(
            self.sWorkspace_output_hexwatershed, "domain.txt"
        )
        try:
            with open(sFilename_domain_characteristics) as f:
                for sLine in f:
                    if "Total number of outlets:" in sLine:
                        parts = sLine.split(":")
                        if len(parts) >= 2:
                            try:
                                self.nOutlet = int(parts[1].strip())
                            except ValueError:
                                raise ValueError("Failed to parse nOutlet value as integer")
        except FileNotFoundError:
            raise FileNotFoundError(
                f"Domain characteristics file not found: {sFilename_domain_characteristics}"
            )

    def pyhexwatershed_analyze(self):
        # a list of analysis was done within the C++ backend
        # additional analysis can be implemented here
        if self.iFlag_analysis == 1:
            pass
        return

    def pyhexwatershed_evaluate(self):
        if self.iFlag_evaluation == 1:
            pass
        return

    def pyhexwatershed_export(self):
        """
        #https://hexwatershed.readthedocs.io/en/latest/application/application.html#simulation-results
        """
        print("Started export results")
        ptimer = pytimer()
        ptimer.start()
        # polyline

        if self.iFlag_global == 1:  # we do not have the polyline information
            self.pyhexwatershed_export_flow_direction()
            self.pyhexwatershed_export_all_polygon_variables()
        else:
            if self.iFlag_multiple_outlet == 1:
                self.pyhexwatershed_postrun()
                ptimer = pytimer()
                print("Started exporting flow direction")
                ptimer.start()
                self.pyhexwatershed_export_flow_direction()
                self.pyhexwatershed_export_stream_segment()
                self.pyhexwatershed_export_all_polygon_variables()
            else:
                # if the pyflowline does not turn on flowline,
                # then we need to include at least one watershed
                self.pyhexwatershed_export_flow_direction()
                self.pyhexwatershed_export_stream_segment()

                # polygon
                # self.pyhexwatershed_export_elevation()
                # self.pyhexwatershed_export_slope()
                # self.pyhexwatershed_export_drainage_area()
                # self.pyhexwatershed_export_travel_distance()

                # we can also save a geojson that has all the information
                self.pyhexwatershed_export_all_polygon_variables()
                # self.pyhexwatershed_export_all_polyline_variables()
                pass

        ptimer.stop()
        sys.stdout.flush()
        return

    def pyhexwatershed_change_model_parameter(self, sVariable_in, dValue, iFlag_basin_in=None):
        if iFlag_basin_in is None:
            if hasattr(self, sVariable_in):
                # get default data type
                sType_default = type(getattr(self, sVariable_in))
                # get the data type of the input value
                sType_input = type(dValue)
                if sType_default == sType_input:
                    setattr(self, sVariable_in, dValue)
                    pass
                else:
                    print("Incorrect data type for the input value: " + sVariable_in)
                return True
            else:
                print(
                    "This model parameter is unknown, please check the full parameter list in the documentation: "
                    + sVariable_in
                )
                return False

        else:
            # this mean the variable is in the basin object
            for pBasin in self.aBasin:
                if hasattr(pBasin, sVariable_in):
                    # get default data type
                    sType_default = type(getattr(pBasin, sVariable_in))
                    sType_input = type(dValue)
                    if sType_default == sType_input:
                        setattr(pBasin, sVariable_in, dValue)
                    else:
                        print("Incorrect data type for the input value: " + sVariable_in)
                        return False
                else:
                    print(
                        "This model parameter is unknown, please check the full parameter list in the documentation: "
                        + sVariable_in
                    )
                    return False

    def pyhexwatershed_export_stream_segment(self):
        """
        https://hexwatershed.readthedocs.io/en/latest/application/application.html#simulation-results
        """

        iFlag_flowline = self.iFlag_flowline
        nWatershed = self.nOutlet

        if self.iFlag_global == 1:  # we do not output global scale stream segment yet
            sFilename_json = self.sFilename_hexwatershed_json
            return

        else:
            if self.iFlag_multiple_outlet == 1:
                for iWatershed in range(1, nWatershed + 1):
                    pBasin = self.aBasin[iWatershed - 1]
                    sFilename_stream_edge = pBasin.sFilename_stream_edge_json
                    sFilename_stream_edge_geojson = pBasin.sFilename_stream_edge
                    sFilename_stream_segment_geojson = pBasin.sFilename_stream_segment
                    point = dict()
                    point["dLongitude_degree"] = pBasin.dLongitude_outlet_degree
                    point["dLatitude_degree"] = pBasin.dLatitude_outlet_degree
                    pVertex_outlet = pyvertex(point)
                    export_json_to_geojson_polyline(
                        sFilename_stream_edge, sFilename_stream_edge_geojson
                    )
                    merge_stream_edge_to_stream_segment(
                        sFilename_stream_edge_geojson,
                        sFilename_stream_segment_geojson,
                        pVertex_outlet,
                    )
                return
            else:
                # use the only one basin
                if iFlag_flowline == 1:  # we usually has one outlet
                    # for iWatershed in range(1, nWatershed+1):
                    iWatershed = 1
                    pBasin = self.aBasin[iWatershed - 1]
                    pBasin_pyflowline = self.pPyFlowline.aBasin[iWatershed - 1]
                    sFilename_stream_edge = pBasin.sFilename_stream_edge_json
                    sFilename_stream_edge_geojson = pBasin.sFilename_stream_edge
                    sFilename_stream_segment_geojson = pBasin.sFilename_stream_segment

                    point = dict()
                    point["dLongitude_degree"] = pBasin_pyflowline.dLongitude_outlet_degree
                    point["dLatitude_degree"] = pBasin_pyflowline.dLatitude_outlet_degree
                    pVertex_outlet = pyvertex(point)
                    aVariable_json_in = ["lStream_segment"]
                    aVariable_geojson_out = ["stream_segment"]
                    aVariable_type_out = [1]
                    export_json_to_geojson_polyline(
                        sFilename_stream_edge,
                        sFilename_stream_edge_geojson,
                        aVariable_json_in,
                        aVariable_geojson_out,
                        aVariable_type_out,
                    )
                    merge_stream_edge_to_stream_segment(
                        sFilename_stream_edge_geojson,
                        sFilename_stream_segment_geojson,
                        pVertex_outlet,
                    )
                else:  # even there is no flowline, it could be elevation-based simulation
                    iWatershed = 1
                    pBasin = self.aBasin[iWatershed - 1]
                    sFilename_stream_edge = pBasin.sFilename_stream_edge_json
                    sFilename_stream_edge_geojson = pBasin.sFilename_stream_edge
                    sFilename_stream_segment_geojson = pBasin.sFilename_stream_segment
                    aVariable_json_in = ["lStream_segment"]
                    aVariable_geojson_out = ["stream_segment"]
                    aVariable_type_out = [1]
                    export_json_to_geojson_polyline(
                        sFilename_stream_edge,
                        sFilename_stream_edge_geojson,
                        aVariable_json_in,
                        aVariable_geojson_out,
                        aVariable_type_out,
                    )
                    # how about segment? maybe a lightly different function is needed.
                    # we can extract the outlet from the watershed txt file
                    sFilename_watershed_characteristics = (
                        pBasin.sFilename_watershed_characteristics_txt
                    )
                    # read the txt and get the outlet location
                    dummy_data = text_reader_string(
                        sFilename_watershed_characteristics, iSkipline_in=1, cDelimiter_in=":"
                    )
                    # find which line has the longitude and latitude
                    lIndex_longtitude = np.where(dummy_data[:, 0] == "Outlet longitude degree")[0]
                    lIndex_latitude = np.where(dummy_data[:, 0] == "Outlet latitude degree")[0]
                    dLongitude_outlet_longitude = float(dummy_data[lIndex_longtitude, 1])
                    dLatitude_outlet_latitude = float(dummy_data[lIndex_latitude, 1])
                    point = dict()
                    point["dLongitude_degree"] = dLongitude_outlet_longitude
                    point["dLatitude_degree"] = dLatitude_outlet_latitude
                    pVertex_outlet = pyvertex(point)
                    merge_stream_edge_to_stream_segment(
                        sFilename_stream_edge_geojson,
                        sFilename_stream_segment_geojson,
                        pVertex_outlet,
                    )

                    pass

        return

    def pyhexwatershed_export_flow_direction(self):
        """
        #https://hexwatershed.readthedocs.io/en/latest/application/application.html#simulation-results
        """

        if self.iFlag_global == 1:
            sFilename_json = self.sFilename_hexwatershed_json
            sFilename_geojson = self.sFilename_flow_direction
            export_json_to_geojson_polyline(sFilename_json, sFilename_geojson)

        else:
            if self.iFlag_multiple_outlet == 1:
                sFilename_json = self.sFilename_hexwatershed_json
                sFilename_geojson = self.sFilename_flow_direction
                export_json_to_geojson_polyline(sFilename_json, sFilename_geojson)
            else:
                iWatershed = 1
                pBasin = self.aBasin[iWatershed - 1]
                # use the only one basin
                sFilename_json = pBasin.sFilename_watershed_json
                sFilename_geojson = pBasin.sFilename_flow_direction

                aVariable_json = ["lStream_segment", "dDrainage_area"]  # new names

                aVariable_geojson = ["stream_segment", "drainage_area"]
                aVariable_type_out = [1, 2]
                export_json_to_geojson_polyline(
                    sFilename_json,
                    sFilename_geojson,
                    aVariable_json,
                    aVariable_geojson,
                    aVariable_type_out,
                )

                # convert to geoparquet for visualization
                convert_vector_format(
                    sFilename_geojson, sFilename_geojson.replace(".geojson", ".parquet")
                )

    def pyhexwatershed_export_elevation(self):
        """

        https://hexwatershed.readthedocs.io/en/latest/application/application.html#simulation-results
        """

        sFilename_json = self.sFilename_hexwatershed_json
        sFilename_geojson = self.sFilename_elevation
        aVariable_json = ["dElevation"]
        aVariable_geojson = ["elevation"]
        export_json_to_geojson_polygon(
            sFilename_json, sFilename_geojson, aVariable_json, aVariable_geojson
        )

    def pyhexwatershed_export_slope(self):

        sFilename_json = self.sFilename_hexwatershed_json
        sFilename_geojson = self.sFilename_slope
        aVariable_json = ["dSlope_between"]
        aVariable_geojson = ["slope"]
        export_json_to_geojson_polygon(
            sFilename_json, sFilename_geojson, aVariable_json, aVariable_geojson
        )

    def pyhexwatershed_export_drainage_area(self):
        sFilename_json = self.sFilename_hexwatershed_json
        sFilename_geojson = self.sFilename_drainage_area
        aVariable_json = ["dDrainage_area"]
        aVariable_geojson = ["draiange_area"]
        export_json_to_geojson_polygon(
            sFilename_json, sFilename_geojson, aVariable_json, aVariable_geojson
        )

    # starting from here, we will save watershed-level files

    def pyhexwatershed_export_travel_distance(self):

        nWatershed = self.nOutlet
        if self.iFlag_flowline == 1:
            for iWatershed in range(1, nWatershed + 1):
                pBasin = self.aBasin[iWatershed - 1]
                sFilename_json = pBasin.sFilename_watershed_json
                sFilename_geojson = pBasin.sFilename_distance_to_outlet
                aVariable_json = ["dDistance_to_watershed_outlet"]
                aVariable_geojson = ["travel_distance"]
                aVariable_type = [2]
                export_json_to_geojson_polygon(
                    sFilename_json,
                    sFilename_geojson,
                    aVariable_json,
                    aVariable_geojson,
                    aVariable_type,
                )
                pass

    def pyhexwatershed_export_all_polyline_variables(self):
        sFilename_json = self.sFilename_hexwatershed_json
        sFilename_geojson = self.sFilename_variable_polyline
        #
        aVariable_json = ["iStream_segment"]
        aVariable_geojson = ["stream_segment"]
        export_json_to_geojson_polyline(
            sFilename_json, sFilename_geojson, aVariable_json, aVariable_geojson
        )
        return

    def pyhexwatershed_export_all_polygon_variables(self):
        """
        Export all the polygon based variable into a single geojson file
        """
        if self.iFlag_global == 1:
            sFilename_json = self.sFilename_hexwatershed_json
            sFilename_geojson = self.sFilename_variable_polygon
            pass
        else:
            if self.iFlag_multiple_outlet == 1:
                sFilename_json = self.sFilename_hexwatershed_json
                sFilename_geojson = self.sFilename_variable_polygon
            else:
                iWatershed = 1
                pBasin = self.aBasin[iWatershed - 1]
                # use the only one basin
                sFilename_json = pBasin.sFilename_watershed_json
                sFilename_geojson = pBasin.sFilename_variable_polygon

        if self.iMesh_type == 4:  # mpas mesh
            aVariable_json = [
                "lSubbasin",
                "lHillslope",
                "dArea",
                "dElevation",
                "dSlope_between",
                "dDrainage_area",
                "dDistance_to_watershed_outlet",
            ]  # profile not enabled
            aVariable_geojson = [
                "subbasin",
                "hillslope",
                "area",
                "elevation",
                "slope",
                "drainage_area",
                "travel_distance",
            ]
        else:
            aVariable_json = [
                "lSubbasin",
                "lHillslope",
                "dArea",
                "dElevation",
                "dSlope_between",
                "dDrainage_area",
                "dDistance_to_watershed_outlet",
            ]  # profile not enabled
            aVariable_geojson = [
                "subbasin",
                "hillslope",
                "area",
                "elevation",
                "slope",
                "drainage_area",
                "travel_distance",
            ]

        aVariable_type = [1, 1, 2, 2, 2, 2, 2]
        if self.iFlag_elevation_profile == 1:
            aVariable_json.extend(["dElevation_profile", "dSlope_profile"])
            aVariable_geojson.extend(["elevation_profile", "slope_profile"])
            aVariable_type.extend([2, 2])
        export_json_to_geojson_polygon(
            sFilename_json, sFilename_geojson, aVariable_json, aVariable_geojson, aVariable_type
        )
        # convert to geoparquet for visualization
        sFilename_parquet = sFilename_geojson.replace(".geojson", ".parquet")
        convert_vector_format(sFilename_geojson, sFilename_parquet)
        # because each geojson file has many small polygons, we can merge them into large polygons
        # get the folder of the geojson
        sFolder = os.path.dirname(sFilename_geojson)
        sFilename_subbasin = os.path.join(
            sFolder, "subbasin.parquet"
        )  # sFilename_geojson.replace('.geojson','_subbasin.parquet')
        merge_cell_to_polygon(sFilename_parquet, sFilename_subbasin, "subbasin")
        sFilename_hillslope = os.path.join(
            sFolder, "hillslope.parquet"
        )  # sFilename_geojson.replace('.geojson','_hillslope.parquet')
        merge_cell_to_polygon(sFilename_parquet, sFilename_hillslope, "hillslope")

        return

    # Method aliases for intuitive OOP workflow
    setup = pyhexwatershed_setup
    run_pyflowline = pyhexwatershed_run_pyflowline
    run_hexwatershed = pyhexwatershed_run_hexwatershed
    assign_elevation_to_cells = pyhexwatershed_assign_elevation_to_cells
    update_outlet = pyhexwatershed_update_outlet
    generate_bash_script = pyhexwatershed_generate_bash_script
    analyze = pyhexwatershed_analyze
    export = pyhexwatershed_export
    change_model_parameter = pyhexwatershed_change_model_parameter
    export_config = pyhexwatershed_export_config
    postrun = pyhexwatershed_postrun
    evaluate = pyhexwatershed_evaluate
