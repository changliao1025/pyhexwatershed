"""Test elevation profile extraction and assignment in assign_elevation_to_cells."""

import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from pyhexwatershed.classes.pycase import filter_valid_elevation, hexwatershedcase


class DummyCell:
    def __init__(self, cellid, lon=-78.0, lat=42.0):
        self.lCellID = cellid
        self.dLongitude_center_degree = lon
        self.dLatitude_center_degree = lat
        self.dElevation_mean = -9999.0
        self.dElevation_profile0 = -9999.0
        self.aElevation_profile = None
        self.dz = -9999.0
        self.aNeighbor_land = []
        self.nNeighbor_land = 0


class TestAssignElevationProfile(unittest.TestCase):
    def setUp(self):
        self.case = hexwatershedcase.__new__(hexwatershedcase)
        self.case.pPyFlowline = MagicMock()
        self.case.iFlag_elevation_profile = 1
        self.case.iFlag_resample_method = 2
        self.case.sFilename_dem = "dummy_dem.tif"
        self.case.sFilename_mesh = "dummy_mesh.geojson"

    @patch("pyhexwatershed.classes.pycase.gdal_read_geotiff_file")
    @patch("pyhexwatershed.classes.pycase.gdal.Open")
    @patch("pyhexwatershed.classes.pycase.os.path.exists")
    def test_assign_elevation_with_uraster(self, mock_exists, mock_gdal_open, mock_read_geotiff):
        mock_exists.return_value = True
        mock_read_geotiff.return_value = {
            "dataOut": np.zeros((10, 10)),
            "pixelWidth": 0.01,
            "pixelHeight": -0.01,
            "originX": -78.5,
            "originY": 42.5,
            "nrow": 10,
            "ncolumn": 10,
            "missingValue": -9999.0,
            "projection": "",
        }

        cell1 = DummyCell(1)
        cell2 = DummyCell(2)
        cell1.aNeighbor_land = [2]
        cell2.aNeighbor_land = [1]
        self.case.pPyFlowline.aCell = [cell1, cell2]

        # Mock URaster returning pixel values for cells 1 and 2
        # cell 1: pixels 10 to 100
        # cell 2: pixels 200 to 300
        pixels_c1 = np.linspace(10.0, 100.0, 50, dtype=np.float32)
        pixels_c2 = np.linspace(200.0, 300.0, 50, dtype=np.float32)

        mock_uraster_instance = MagicMock()
        mock_uraster_instance.extract_raster_data.return_value = {
            1: pixels_c1,
            2: pixels_c2,
        }

        with patch.dict(
            "sys.modules",
            {"uraster": MagicMock(URaster=MagicMock(return_value=mock_uraster_instance))},
        ):
            result_cells = self.case.pyhexwatershed_assign_elevation_to_cells()

        self.assertEqual(len(result_cells), 2)

        # Check cell 1
        expected_mean_1 = float(np.mean(pixels_c1))
        expected_fracs = (np.arange(10, dtype=np.float64) + 1.0) / 10.0
        expected_profile_1 = [float(x) for x in np.quantile(pixels_c1, expected_fracs)]
        expected_p10_1 = float(expected_profile_1[0])

        self.assertAlmostEqual(cell1.dElevation_mean, expected_mean_1, places=3)
        self.assertAlmostEqual(cell1.dElevation_profile0, expected_p10_1, places=3)
        self.assertEqual(len(cell1.aElevation_profile), 10)
        for val, exp in zip(cell1.aElevation_profile, expected_profile_1):
            self.assertAlmostEqual(val, exp, places=3)

        # Check cell 2
        expected_mean_2 = float(np.mean(pixels_c2))
        expected_profile_2 = [float(x) for x in np.quantile(pixels_c2, expected_fracs)]
        expected_p10_2 = float(expected_profile_2[0])

        self.assertAlmostEqual(cell2.dElevation_mean, expected_mean_2, places=3)
        self.assertAlmostEqual(cell2.dElevation_profile0, expected_p10_2, places=3)
        self.assertEqual(len(cell2.aElevation_profile), 10)

    @patch("pyhexwatershed.classes.pycase.gdal_read_geotiff_file")
    @patch("pyhexwatershed.classes.pycase.gdal.Open")
    @patch("pyhexwatershed.classes.pycase.os.path.exists")
    def test_assign_elevation_missing_value_filtered(
        self, mock_exists, mock_gdal_open, mock_read_geotiff
    ):
        mock_exists.return_value = True
        mock_read_geotiff.return_value = {
            "dataOut": np.zeros((10, 10)),
            "pixelWidth": 0.01,
            "pixelHeight": -0.01,
            "originX": -78.5,
            "originY": 42.5,
            "nrow": 10,
            "ncolumn": 10,
            "missingValue": -9999.0,
            "projection": "",
        }

        cell1 = DummyCell(1)
        self.case.pPyFlowline.aCell = [cell1]

        # Pixels with -9999.0 and np.nan mixed with valid values [100.0, 200.0, 300.0]
        raw_pixels = np.array([-9999.0, np.nan, 100.0, 200.0, 300.0, -9999.0], dtype=np.float32)
        valid_subset = np.array([100.0, 200.0, 300.0], dtype=np.float32)

        mock_uraster_instance = MagicMock()
        mock_uraster_instance.extract_raster_data.return_value = {1: raw_pixels}

        with patch.dict(
            "sys.modules",
            {"uraster": MagicMock(URaster=MagicMock(return_value=mock_uraster_instance))},
        ):
            result_cells = self.case.pyhexwatershed_assign_elevation_to_cells()

        self.assertEqual(len(result_cells), 1)
        expected_mean = float(np.mean(valid_subset))
        self.assertAlmostEqual(cell1.dElevation_mean, expected_mean, places=3)
        self.assertAlmostEqual(cell1.dElevation_mean, 200.0, places=3)

    @patch("pyhexwatershed.classes.pycase.gdal_read_geotiff_file")
    @patch("pyhexwatershed.classes.pycase.gdal.Open")
    @patch("pyhexwatershed.classes.pycase.os.path.exists")
    def test_assign_elevation_uraster_profile_off(
        self, mock_exists, mock_gdal_open, mock_read_geotiff
    ):
        self.case.iFlag_elevation_profile = 0
        self.case.iFlag_resample_method = 2  # polygon zonal method using URaster
        mock_exists.return_value = True
        mock_read_geotiff.return_value = {
            "dataOut": np.zeros((10, 10)),
            "pixelWidth": 0.01,
            "pixelHeight": -0.01,
            "originX": -78.5,
            "originY": 42.5,
            "nrow": 10,
            "ncolumn": 10,
            "missingValue": -9999.0,
            "projection": "",
        }

        cell1 = DummyCell(1)
        self.case.pPyFlowline.aCell = [cell1]
        raw_pixels = np.array([50.0, 60.0, 70.0], dtype=np.float32)

        mock_uraster_instance = MagicMock()
        mock_uraster_instance.extract_raster_data.return_value = {1: raw_pixels}

        with patch.dict(
            "sys.modules",
            {"uraster": MagicMock(URaster=MagicMock(return_value=mock_uraster_instance))},
        ):
            result_cells = self.case.pyhexwatershed_assign_elevation_to_cells()

        self.assertEqual(len(result_cells), 1)
        self.assertAlmostEqual(cell1.dElevation_mean, 60.0, places=3)
        # Profile attribute is not populated when iFlag_elevation_profile is 0
        self.assertIsNone(cell1.aElevation_profile)

    @patch("pyhexwatershed.classes.pycase.gdal_read_geotiff_file")
    @patch("pyhexwatershed.classes.pycase.gdal.Open")
    @patch("pyhexwatershed.classes.pycase.os.path.exists")
    def test_assign_elevation_profile_off(self, mock_exists, mock_gdal_open, mock_read_geotiff):
        self.case.iFlag_elevation_profile = 0
        self.case.iFlag_resample_method = 1  # nearest neighbor
        mock_exists.return_value = False
        mock_read_geotiff.return_value = {
            "dataOut": np.full((10, 10), 55.0, dtype=np.float32),
            "pixelWidth": 0.01,
            "pixelHeight": -0.01,
            "originX": -78.5,
            "originY": 42.5,
            "nrow": 10,
            "ncolumn": 10,
            "missingValue": -9999.0,
            "projection": "",
        }

        cell1 = DummyCell(1, lon=-78.45, lat=42.45)
        self.case.pPyFlowline.aCell = [cell1]

        result_cells = self.case.pyhexwatershed_assign_elevation_to_cells()
        self.assertEqual(len(result_cells), 1)
        self.assertAlmostEqual(cell1.dElevation_mean, 55.0, places=3)
        # When elevation_profile flag is off, profile is not populated
        self.assertIsNone(cell1.aElevation_profile)


class TestFilterValidElevation(unittest.TestCase):
    def test_filter_empty_or_none(self):
        np.testing.assert_array_equal(filter_valid_elevation(None), np.array([], dtype=np.float64))
        np.testing.assert_array_equal(filter_valid_elevation([]), np.array([], dtype=np.float64))

    def test_filter_nan_inf(self):
        data = [10.0, np.nan, 20.0, np.inf, -np.inf, 30.0]
        result = filter_valid_elevation(data)
        np.testing.assert_array_equal(result, np.array([10.0, 20.0, 30.0]))

    def test_filter_missing_value_and_sentinels(self):
        data = [-9999.0, -99999.0, -32768.0, 100.0, 200.0, -10000.0]
        # Custom missing value -32768.0
        result = filter_valid_elevation(data, missing_val=-32768.0)
        np.testing.assert_array_equal(result, np.array([100.0, 200.0]))

    def test_filter_2d_array(self):
        data = np.array([[1.0, np.nan], [-9999.0, 4.0]])
        result = filter_valid_elevation(data)
        np.testing.assert_array_equal(result, np.array([1.0, 4.0]))


if __name__ == "__main__":
    unittest.main()
