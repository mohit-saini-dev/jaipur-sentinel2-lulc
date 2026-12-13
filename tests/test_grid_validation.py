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

    def test_unsupported_resolution_is_rejected(self):
        with MemoryFile() as memory_file:
            with self.open_source(memory_file) as src:
                with self.assertRaisesRegex(ValueError, "Unsupported source resolution"):
                    MODULE.check_window(src, 30)

    def test_valid_10m_grid(self):
        with MemoryFile() as memory_file:
            with self.open_source(memory_file) as src:
                window, transform = MODULE.check_window(src, 10)

                self.assertEqual(int(window.width), 2000)
                self.assertEqual(int(window.height), 2200)
                self.assertEqual(transform, MODULE.TARGET_TRANSFORM)

    def test_missing_crs_is_rejected(self):
        with MemoryFile() as memory_file:
            with self.open_source(memory_file, crs=None) as src:
                with self.assertRaisesRegex(ValueError, "Unexpected CRS"):
                    MODULE.check_window(src, 10)

    def test_valid_20m_grid(self):
        transform = Affine(
            20.0, 0.0, 560000.0,
            0.0, -20.0, 2995000.0,
        )

        with MemoryFile() as memory_file:
            with self.open_source(memory_file, transform=transform) as src:
                window, _ = MODULE.check_window(src, 20)

                self.assertEqual(int(window.width), 1000)
                self.assertEqual(int(window.height), 1100)



if __name__ == "__main__":
    unittest.main()
