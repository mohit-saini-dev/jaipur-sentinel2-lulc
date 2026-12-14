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
