import unittest

from affine import Affine
from rasterio.io import MemoryFile

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "04_prepare_features.py"
SPEC = spec_from_file_location("prepare_features", MODULE_PATH)
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TestSourceMetadata(unittest.TestCase):

    def validate_raster(self, dtype, nodata, expected_dtype, asset_name, count=1):
        with MemoryFile() as memory_file:
            with memory_file.open(
                driver="GTiff",
                width=10,
                height=10,
                count=count,
                dtype=dtype,
                nodata=nodata,
                crs="EPSG:32643",
                transform=Affine(10, 0, 571500, 0, -10, 2988500),
            ) as src:
                MODULE.check_source_metadata(
                    src, expected_dtype, asset_name
                )

    def test_valid_reflectance_metadata(self):
        self.validate_raster("uint16", 0, "uint16", "B04")

    def test_valid_scl_metadata(self):
        self.validate_raster("uint8", 0, "uint8", "SCL")

    def test_multiple_bands_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "B04"):
            self.validate_raster("uint16", 0, "uint16", "B04", count=2)

    def test_wrong_data_type_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "B04"):
            self.validate_raster("uint8", 0, "uint16", "B04")

    def test_wrong_nodata_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "B08"):
            self.validate_raster("uint16", 1, "uint16", "B08")

    def test_missing_nodata_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "B04"):
            self.validate_raster("uint16", None, "uint16", "B04")


if __name__ == "__main__":
    unittest.main()
