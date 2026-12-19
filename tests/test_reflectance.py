import unittest
import numpy as np
from unittest.mock import MagicMock, patch

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "04_prepare_features.py"
SPEC = spec_from_file_location("prepare_features", MODULE_PATH)
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TestReflectanceConversion(unittest.TestCase):

    def test_valid_conversion(self):
        raw = np.array([1000, 11000, 12000], dtype=np.uint16)
        result = MODULE.convert_dn_to_reflectance(raw)
        np.testing.assert_allclose(result, [0.0, 1.0, 1.1])

    def test_zero_is_nodata(self):
        raw = np.array([0, 1000, 0], dtype=np.uint16)
        result = MODULE.convert_dn_to_reflectance(raw)
        self.assertTrue(np.isnan(result[0]))
        self.assertEqual(result[1], 0.0)
        self.assertTrue(np.isnan(result[2]))

    def test_non_uint16_input_is_rejected(self):
        raw = np.array([1000, 11000], dtype=np.int16)

        with self.assertRaisesRegex(ValueError, "must be uint16"):
            MODULE.convert_dn_to_reflectance(raw)

    def test_output_dtype(self):
        raw = np.array([1000, 15000], dtype=np.uint16)
        result = MODULE.convert_dn_to_reflectance(raw)
        self.assertEqual(result.dtype, np.float32)

    def test_empty_uint16_array_returns_empty_float32(self):
        raw = np.array([], dtype=np.uint16)

        result = MODULE.convert_dn_to_reflectance(raw)

        self.assertEqual(result.shape, (0,))
        self.assertEqual(result.dtype, np.float32)

    def test_values_above_one_are_preserved(self):
        raw = np.array([12000], dtype=np.uint16)
        result = MODULE.convert_dn_to_reflectance(raw)
        self.assertGreater(result[0], 1.0)


class TestReflectanceReading(unittest.TestCase):

    def test_reads_requested_band_using_10m_window(self):
        raw = np.array([[1000, 11000]], dtype=np.uint16)

        source = MagicMock()
        source.read.return_value = raw

        scene = MagicMock()
        scene.assets = {"B04": MagicMock(href="B04_asset_href")}

        expected_window = object()

        with (
            patch.object(MODULE.rasterio, "open") as raster_open,
            patch.object(
                MODULE, "check_window",
                return_value=(expected_window, MODULE.TARGET_TRANSFORM)
            ) as check_window,
            patch.object(MODULE, "check_source_metadata") as metadata_check,
        ):
            raster_open.return_value.__enter__.return_value = source

            result = MODULE.read_reflectance(scene, "B04")

        raster_open.assert_called_once_with("B04_asset_href")
        check_window.assert_called_once_with(source, 10)
        metadata_check.assert_called_once_with(source, "uint16", "B04")
        source.read.assert_called_once_with(1, window=expected_window)

        np.testing.assert_allclose(result, [[0.0, 1.0]])
        self.assertEqual(result.dtype, np.float32)

    def test_invalid_metadata_prevents_pixel_reading(self):
        source = MagicMock()

        scene = MagicMock()
        scene.assets = {"B04": MagicMock(href="B04_asset_href")}

        with (
            patch.object(MODULE.rasterio, "open") as raster_open,
            patch.object(
                MODULE,
                "check_window",
                return_value=(object(), MODULE.TARGET_TRANSFORM),
            ) as check_window,
            patch.object(
                MODULE,
                "check_source_metadata",
                side_effect=ValueError("Unexpected data type or NoData for B04."),
            ),
        ):
            raster_open.return_value.__enter__.return_value = source

            with self.assertRaisesRegex(ValueError, "B04"):
                MODULE.read_reflectance(scene, "B04")

        check_window.assert_called_once_with(source, 10)
        source.read.assert_not_called()

if __name__ == "__main__":
    unittest.main()
