import unittest
from unittest.mock import patch

import numpy as np

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "04_prepare_features.py"
SPEC = spec_from_file_location("prepare_features", MODULE_PATH)
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TestQAWriterValidation(unittest.TestCase):

    def make_masks(self):
        shape = (MODULE.TARGET_HEIGHT, MODULE.TARGET_WIDTH)
        return tuple(np.zeros(shape, dtype=bool) for _ in range(3))

    def test_valid_masks_are_written_to_correct_bands(self):
        source_valid, analysis_valid, review_flag = self.make_masks()
        source_valid[0, 0] = True
        source_valid[1, 1] = True
        source_valid[2, 2] = True

        analysis_valid[1, 1] = True
        review_flag[2, 2] = True

        with patch.object(MODULE.rasterio, "open") as raster_open:
            MODULE.write_qa(source_valid, analysis_valid, review_flag)

        dst = raster_open.return_value.__enter__.return_value

        self.assertEqual(raster_open.call_args.args, (MODULE.QA_PATH, "w"))
        self.assertEqual(raster_open.call_args.kwargs["count"], 3)
        self.assertEqual(raster_open.call_args.kwargs["dtype"], "uint8")
        self.assertEqual(dst.write.call_count, 3)

        for index, expected in enumerate(
            (source_valid, analysis_valid, review_flag), start=1
        ):
            written_array, band = dst.write.call_args_list[index - 1].args
            np.testing.assert_array_equal(written_array, expected.astype(np.uint8))
            self.assertEqual(band, index)

        self.assertEqual(
            [item.args for item in dst.set_band_description.call_args_list],
            [
                (1, "source_data_valid"),
                (2, "primary_analysis_valid"),
                (3, "scl_review_flag"),
            ],
        )

    def test_wrong_source_valid_shape_is_rejected(self):
        source_valid, analysis_valid, review_flag = self.make_masks()
        source_valid = source_valid[:-1, :]

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "source_valid"):
                MODULE.write_qa(source_valid, analysis_valid, review_flag)

        raster_open.assert_not_called()

    def test_wrong_analysis_valid_shape_is_rejected(self):
        source_valid, analysis_valid, review_flag = self.make_masks()
        analysis_valid = analysis_valid[:-1, :]

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "analysis_valid"):
                MODULE.write_qa(source_valid, analysis_valid, review_flag)

        raster_open.assert_not_called()

    def test_wrong_review_flag_shape_is_rejected(self):
        source_valid, analysis_valid, review_flag = self.make_masks()
        review_flag = review_flag[:-1, :]

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "review_flag"):
                MODULE.write_qa(source_valid, analysis_valid, review_flag)

        raster_open.assert_not_called()


    def test_analysis_valid_outside_source_valid_is_rejected(self):
        source_valid, analysis_valid, review_flag = self.make_masks()
        analysis_valid[0, 0] = True

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "analysis_valid"):
                MODULE.write_qa(source_valid, analysis_valid, review_flag)

        raster_open.assert_not_called()

    def test_review_flag_outside_source_valid_is_rejected(self):
        source_valid, analysis_valid, review_flag = self.make_masks()
        review_flag[0, 0] = True

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "review_flag"):
                MODULE.write_qa(source_valid, analysis_valid, review_flag)

        raster_open.assert_not_called()

    def test_non_boolean_analysis_mask_is_rejected(self):
        source_valid, analysis_valid, review_flag = self.make_masks()
        analysis_valid = analysis_valid.astype(np.uint8)

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "analysis_valid"):
                MODULE.write_qa(source_valid, analysis_valid, review_flag)

        raster_open.assert_not_called()

    def test_non_boolean_review_flag_is_rejected(self):
        source_valid, analysis_valid, review_flag = self.make_masks()
        review_flag = review_flag.astype(np.uint8)

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "review_flag"):
                MODULE.write_qa(source_valid, analysis_valid, review_flag)

        raster_open.assert_not_called()

    def test_non_boolean_source_mask_is_rejected(self):
        source_valid, analysis_valid, review_flag = self.make_masks()
        source_valid = source_valid.astype(np.uint8)

        with patch.object(MODULE.rasterio, "open") as raster_open:
            with self.assertRaisesRegex(ValueError, "source_valid"):
                MODULE.write_qa(source_valid, analysis_valid, review_flag)

        raster_open.assert_not_called()


if __name__ == "__main__":
    unittest.main()
