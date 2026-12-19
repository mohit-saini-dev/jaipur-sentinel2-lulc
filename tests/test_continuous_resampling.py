import unittest
from unittest.mock import patch

import numpy as np

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "04_prepare_features.py"
SPEC = spec_from_file_location("prepare_features", MODULE_PATH)
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TestContinuousResampling(unittest.TestCase):

    def test_resampling_uses_expected_grid_and_nodata_settings(self):
        raw = np.array(
            [[3000, 0],
             [5000, 7000]],
            dtype=np.uint16,
        )

        source = unittest.mock.MagicMock()
        source.read.return_value = raw

        expected_window = object()
        expected_transform = MODULE.Affine(
            20, 0, 571500,
            0, -20, 2988500,
        )

        def fake_reproject(**kwargs):
            kwargs["destination"][0, 0] = 0.25

        with (
            patch.object(MODULE.rasterio, "open") as raster_open,
            patch.object(
                MODULE, "check_window",
                return_value=(expected_window, expected_transform),
            ),
            patch.object(MODULE, "check_source_metadata") as metadata_check,
            patch.object(
                MODULE, "reproject", side_effect=fake_reproject
            ) as reproject,
        ):
            raster_open.return_value.__enter__.return_value = source

            result = MODULE.read_resampled_continuous(
                unittest.mock.MagicMock(), "B11"
            )

        self.assertEqual(
            result.shape,
            (MODULE.TARGET_HEIGHT, MODULE.TARGET_WIDTH),
        )
        self.assertEqual(result.dtype, np.float32)
        self.assertEqual(result[0, 0], 0.25)
        self.assertTrue(np.isnan(result[0, 1]))

        source.read.assert_called_once_with(1, window=expected_window)
        metadata_check.assert_called_once_with(source, "uint16", "B11")

        kwargs = reproject.call_args.kwargs

        expected_source = np.array(
            [[0.2, np.nan],
             [0.4, 0.6]],
            dtype=np.float32,
        )
        np.testing.assert_allclose(
            kwargs["source"],
            expected_source,
            equal_nan=True,
        )

        self.assertTrue(np.isnan(kwargs["src_nodata"]))
        self.assertTrue(np.isnan(kwargs["dst_nodata"]))
        self.assertEqual(kwargs["resampling"], MODULE.Resampling.bilinear)
        self.assertEqual(kwargs["src_transform"], expected_transform)
        self.assertEqual(kwargs["src_crs"], MODULE.TARGET_CRS)
        self.assertEqual(kwargs["dst_transform"], MODULE.TARGET_TRANSFORM)
        self.assertEqual(kwargs["dst_crs"], MODULE.TARGET_CRS)


    def test_invalid_metadata_prevents_pixel_reading(self):
        source = unittest.mock.MagicMock()
        scene = unittest.mock.MagicMock()
        scene.assets = {"B11": unittest.mock.MagicMock(href="B11_asset_href")}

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
                side_effect=ValueError("Unexpected data type or NoData for B11."),
            ),
            patch.object(MODULE, "reproject") as reproject,
        ):
            raster_open.return_value.__enter__.return_value = source

            with self.assertRaisesRegex(ValueError, "B11"):
                MODULE.read_resampled_continuous(scene, "B11")

        check_window.assert_called_once_with(source, 20)
        source.read.assert_not_called()
        reproject.assert_not_called()


if __name__ == "__main__":
    unittest.main()
