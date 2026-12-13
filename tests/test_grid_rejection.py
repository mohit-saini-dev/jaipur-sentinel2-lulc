import unittest

from affine import Affine
from rasterio.io import MemoryFile

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "04_prepare_features.py"
SPEC = spec_from_file_location("prepare_features", MODULE_PATH)
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TestGridValidation(unittest.TestCase):

    def open_source(self, memory_file, crs="EPSG:32643", transform=None):
        if transform is None:
            transform = Affine(
                10.0, 0.0, 560000.0,
                0.0, -10.0, 2995000.0,
            )

        return memory_file.open(
            driver="GTiff",
            width=3200,
            height=3000,
            count=1,
            dtype="uint16",
            crs=crs,
            transform=transform,
            nodata=0,
        )

    def test_wrong_crs_is_rejected(self):
        with MemoryFile() as memory_file:
            with self.open_source(memory_file, crs="EPSG:32642") as src:
                with self.assertRaisesRegex(ValueError, "Unexpected CRS"):
                    MODULE.check_window(src, 10)

    def test_insufficient_coverage_is_rejected(self):
        transform = Affine(
            10.0, 0.0, 580000.0,
            0.0, -10.0, 2995000.0,
        )

        with MemoryFile() as memory_file:
            with self.open_source(memory_file, transform=transform) as src:
                with self.assertRaisesRegex(ValueError, "does not cover"):
                    MODULE.check_window(src, 10)

    def test_misaligned_grid_is_rejected(self):
        transform = Affine(
            10.0, 0.0, 560005.0,
            0.0, -10.0, 2995000.0,
        )

        with MemoryFile() as memory_file:
            with self.open_source(memory_file, transform=transform) as src:
                with self.assertRaisesRegex(ValueError, "not aligned"):
                    MODULE.check_window(src, 10)


if __name__ == "__main__":
    unittest.main()
