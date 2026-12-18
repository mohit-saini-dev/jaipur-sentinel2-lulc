import unittest
import numpy as np

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "04_prepare_features.py"
SPEC = spec_from_file_location("prepare_features", MODULE_PATH)
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TestNormalizedDifference(unittest.TestCase):

    def test_known_values(self):
        first = np.array([0.8, 0.6], dtype=np.float32)
        second = np.array([0.2, 0.4], dtype=np.float32)

        result = MODULE.safe_normalized_difference(first, second)

        np.testing.assert_allclose(result, [0.6, 0.2])

    def test_zero_denominator_returns_nan(self):
        first = np.array([0.5, 0.0], dtype=np.float32)
        second = np.array([-0.5, 0.0], dtype=np.float32)

        result = MODULE.safe_normalized_difference(first, second)

        self.assertTrue(np.all(np.isnan(result)))

    def test_nan_inputs_propagate(self):
        first = np.array([0.8, np.nan], dtype=np.float32)
        second = np.array([0.2, 0.4], dtype=np.float32)

        result = MODULE.safe_normalized_difference(first, second)

        self.assertAlmostEqual(result[0], 0.6)
        self.assertTrue(np.isnan(result[1]))

    def test_infinite_inputs_return_nan(self):
        first = np.array([np.inf, 0.8, 0.6], dtype=np.float32)
        second = np.array([0.2, -np.inf, 0.4], dtype=np.float32)

        result = MODULE.safe_normalized_difference(first, second)

        self.assertTrue(np.isnan(result[0]))
        self.assertTrue(np.isnan(result[1]))
        self.assertAlmostEqual(result[2], 0.2)

    def test_mismatched_input_shapes_are_rejected(self):
        first = np.ones((2, 2), dtype=np.float32)
        second = np.ones((2,), dtype=np.float32)

        with self.assertRaisesRegex(ValueError, "shapes must match"):
            MODULE.safe_normalized_difference(first, second)

    def test_output_dtype(self):
        first = np.array([0.8, 0.6], dtype=np.float64)
        second = np.array([0.2, 0.4], dtype=np.float64)

        result = MODULE.safe_normalized_difference(first, second)

        self.assertEqual(result.dtype, np.float32)


if __name__ == "__main__":
    unittest.main()
