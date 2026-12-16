import unittest
import numpy as np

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

    def test_values_above_one_are_preserved(self):
        raw = np.array([12000], dtype=np.uint16)
        result = MODULE.convert_dn_to_reflectance(raw)
        self.assertGreater(result[0], 1.0)


if __name__ == "__main__":
    unittest.main()
