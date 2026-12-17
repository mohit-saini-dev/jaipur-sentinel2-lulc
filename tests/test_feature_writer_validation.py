import unittest
from unittest.mock import patch

import numpy as np

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "04_prepare_features.py"
SPEC = spec_from_file_location("prepare_features", MODULE_PATH)
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TestFeatureWriterValidation(unittest.TestCase):

    def test_wrong_feature_count_is_rejected_before_writing(self):
        features = [
            np.zeros(
                (MODULE.TARGET_HEIGHT, MODULE.TARGET_WIDTH),
                dtype=np.float32,
            )
        ]

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "Expected 8 feature arrays"):
                MODULE.write_features(features)

        raster_open.assert_not_called()

    def test_non_numeric_feature_is_rejected_before_writing(self):
        features = [
            np.zeros(
                (MODULE.TARGET_HEIGHT, MODULE.TARGET_WIDTH),
                dtype=np.float32,
            )
            for _ in MODULE.FEATURE_NAMES
        ]
        features[0] = np.zeros(
            (MODULE.TARGET_HEIGHT, MODULE.TARGET_WIDTH),
            dtype=object,
        )

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "real numeric dtype"):
                MODULE.write_features(features)

        raster_open.assert_not_called()

    def test_wrong_feature_shape_is_rejected_before_writing(self):
        features = [
            np.zeros(
                (MODULE.TARGET_HEIGHT, MODULE.TARGET_WIDTH),
                dtype=np.float32,
            )
            for _ in MODULE.FEATURE_NAMES
        ]
        features[0] = np.zeros(
            (MODULE.TARGET_HEIGHT - 1, MODULE.TARGET_WIDTH),
            dtype=np.float32,
        )

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "has shape"):
                MODULE.write_features(features)

        raster_open.assert_not_called()

    def test_positive_infinity_is_rejected_before_writing(self):
        features = [
            np.zeros(
                (MODULE.TARGET_HEIGHT, MODULE.TARGET_WIDTH),
                dtype=np.float32,
            )
            for _ in MODULE.FEATURE_NAMES
        ]
        features[0][0, 0] = np.inf

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "infinite values"):
                MODULE.write_features(features)

        raster_open.assert_not_called()

    def test_negative_infinity_is_rejected_before_writing(self):
        features = [
            np.zeros(
                (MODULE.TARGET_HEIGHT, MODULE.TARGET_WIDTH),
                dtype=np.float32,
            )
            for _ in MODULE.FEATURE_NAMES
        ]
        features[0][0, 0] = -np.inf

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "infinite values"):
                MODULE.write_features(features)

        raster_open.assert_not_called()

    def test_nan_is_converted_to_nodata_before_writing(self):
        features = [
            np.ones(
                (MODULE.TARGET_HEIGHT, MODULE.TARGET_WIDTH),
                dtype=np.float32,
            )
            for _ in MODULE.FEATURE_NAMES
        ]
        features[0][0, 0] = np.nan

        with patch.object(MODULE.rasterio, "open") as raster_open:
            MODULE.write_features(features)

        written_array = (
            raster_open.return_value.__enter__.return_value.write
            .call_args_list[0].args[0]
        )

        self.assertEqual(written_array[0, 0], MODULE.NODATA)
        self.assertTrue(np.all(written_array[1:, :] == 1.0))

    def test_finite_feature_values_are_preserved_when_writing(self):
        features = [
            np.full(
                (MODULE.TARGET_HEIGHT, MODULE.TARGET_WIDTH),
                0.25,
                dtype=np.float32,
            )
            for _ in MODULE.FEATURE_NAMES
        ]
        features[0][0, 0] = 0.75
        features[0][0, 1] = -0.5

        with patch.object(MODULE.rasterio, "open") as raster_open:
            MODULE.write_features(features)

        written_array = (
            raster_open.return_value.__enter__.return_value.write
            .call_args_list[0].args[0]
        )

        np.testing.assert_array_equal(written_array, features[0])


if __name__ == "__main__":
    unittest.main()
