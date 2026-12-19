import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "04_prepare_features.py"
SPEC = spec_from_file_location("prepare_features", MODULE_PATH)
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TestSCLResampling(unittest.TestCase):

    def test_resampling_uses_nearest_neighbour_and_zero_nodata(self):
        raw = np.array([[4, 0], [6, 7]], dtype=np.uint8)

        source = MagicMock()
        source.read.return_value = raw

        scene = MagicMock()
        scene.assets["SCL"].href = "sentinel_scl_test.tif"

        expected_window = object()
        expected_transform = MODULE.Affine(
            20, 0, 571500,
            0, -20, 2988500,
        )

        def fake_reproject(**kwargs):
            kwargs["destination"][0, 0] = 4

        with (
            patch.object(MODULE.rasterio, "open") as raster_open,
            patch.object(
                MODULE, "check_window",
                return_value=(expected_window, expected_transform),
            ) as grid_check,
            patch.object(MODULE, "check_source_metadata") as metadata_check,
            patch.object(
                MODULE, "reproject", side_effect=fake_reproject
            ) as reproject,
        ):
            raster_open.return_value.__enter__.return_value = source

            result = MODULE.read_scl(scene)

        self.assertEqual(
            result.shape,
            (MODULE.TARGET_HEIGHT, MODULE.TARGET_WIDTH),
        )
        self.assertEqual(result.dtype, np.uint8)
        self.assertEqual(result[0, 0], 4)
        self.assertEqual(result[0, 1], 0)

        source.read.assert_called_once_with(1, window=expected_window)
        raster_open.assert_called_once_with("sentinel_scl_test.tif")
        grid_check.assert_called_once_with(source, 20)
        metadata_check.assert_called_once_with(source, "uint8", "SCL")

        kwargs = reproject.call_args.kwargs
        self.assertEqual(kwargs["src_nodata"], 0)
        self.assertEqual(kwargs["dst_nodata"], 0)
        self.assertEqual(kwargs["resampling"], MODULE.Resampling.nearest)
        self.assertEqual(kwargs["src_transform"], expected_transform)
        self.assertEqual(kwargs["src_crs"], MODULE.TARGET_CRS)
        self.assertEqual(kwargs["dst_transform"], MODULE.TARGET_TRANSFORM)
        self.assertEqual(kwargs["dst_crs"], MODULE.TARGET_CRS)


if __name__ == "__main__":
    unittest.main()
