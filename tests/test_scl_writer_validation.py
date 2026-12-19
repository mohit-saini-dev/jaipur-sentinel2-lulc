import unittest
from unittest.mock import patch

import numpy as np

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "04_prepare_features.py"
SPEC = spec_from_file_location("prepare_features", MODULE_PATH)
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TestSCLWriterValidation(unittest.TestCase):

    def test_valid_scl_is_written_with_correct_profile(self):
        scl = np.zeros(
            (MODULE.TARGET_HEIGHT, MODULE.TARGET_WIDTH),
            dtype=np.uint8,
        )
        scl[0, 0] = 4
        scl[1, 1] = 6

        with patch.object(MODULE.rasterio, "open") as raster_open:
            MODULE.write_scl(scl)

        dst = raster_open.return_value.__enter__.return_value

        self.assertEqual(raster_open.call_args.args, (MODULE.SCL_PATH, "w"))

        profile = raster_open.call_args.kwargs
        self.assertEqual(profile["driver"], "GTiff")
        self.assertEqual(profile["width"], MODULE.TARGET_WIDTH)
        self.assertEqual(profile["height"], MODULE.TARGET_HEIGHT)
        self.assertEqual(profile["count"], 1)
        self.assertEqual(profile["dtype"], "uint8")
        self.assertEqual(profile["crs"], MODULE.TARGET_CRS)
        self.assertEqual(profile["transform"], MODULE.TARGET_TRANSFORM)
        self.assertEqual(profile["nodata"], 0)
        self.assertEqual(profile["compress"], "deflate")
        self.assertTrue(profile["tiled"])

        written_array, band = dst.write.call_args.args
        np.testing.assert_array_equal(written_array, scl)
        self.assertEqual(band, 1)

        dst.set_band_description.assert_called_once_with(
            1, "SCL_nearest_10m"
        )

    def test_wrong_shape_is_rejected_before_writing(self):
        scl = np.zeros(
            (MODULE.TARGET_HEIGHT - 1, MODULE.TARGET_WIDTH),
            dtype=np.uint8,
        )

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "SCL array has shape"):
                MODULE.write_scl(scl)

        raster_open.assert_not_called()

    def test_wrong_dtype_is_rejected_before_writing(self):
        scl = np.zeros(
            (MODULE.TARGET_HEIGHT, MODULE.TARGET_WIDTH),
            dtype=np.int16,
        )

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "SCL array must have dtype"):
                MODULE.write_scl(scl)

        raster_open.assert_not_called()


if __name__ == "__main__":
    unittest.main()
