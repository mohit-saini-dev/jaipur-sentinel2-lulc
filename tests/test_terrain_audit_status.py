import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "outputs"
    / "exploration"
    / "terrain_audit_status.py"
)
SPEC = spec_from_file_location("terrain_audit_status", MODULE_PATH)
MODULE = module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class TestTerrainAuditStatus(unittest.TestCase):

    def test_both_target_and_ring_have_valid_pixels(self):
        self.assertEqual(
            MODULE.get_assessment_status(44, 131),
            "assessed",
        )

    def test_no_valid_target_pixels(self):
        self.assertEqual(
            MODULE.get_assessment_status(0, 131),
            "no_valid_target_pixels",
        )

    def test_no_valid_ring_pixels(self):
        self.assertEqual(
            MODULE.get_assessment_status(44, 0),
            "no_valid_ring_pixels",
        )

    def test_neither_has_valid_pixels(self):
        self.assertEqual(
            MODULE.get_assessment_status(0, 0),
            "no_valid_target_pixels",
        )


if __name__ == "__main__":
    unittest.main()
