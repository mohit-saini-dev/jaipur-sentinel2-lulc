import unittest

from shapely.geometry import Polygon, box

from spatial_validation import classify_geometry_against_footprint, clip_geometry_to_footprint


class TestSpatialValidation(unittest.TestCase):

    def setUp(self):
        self.footprint = box(0, 0, 100, 100)

    def test_geometry_fully_inside(self):
        geometry = box(10, 10, 40, 40)

        result = classify_geometry_against_footprint(
            geometry, self.footprint
        )

        self.assertEqual(result, "inside")

    def test_geometry_touching_footprint_boundary_is_inside(self):
        geometry = box(0, 10, 40, 40)

        result = classify_geometry_against_footprint(
            geometry, self.footprint
        )

        self.assertEqual(result, "inside")

    def test_geometry_partially_overlapping(self):
        geometry = box(80, 80, 120, 120)

        result = classify_geometry_against_footprint(
            geometry, self.footprint
        )

        self.assertEqual(result, "partial_overlap")

    def test_geometry_outside(self):
        geometry = box(110, 110, 130, 130)

        result = classify_geometry_against_footprint(
            geometry, self.footprint
        )

        self.assertEqual(result, "outside")

    def test_missing_geometry_is_rejected(self):
        with self.assertRaises(ValueError):
            classify_geometry_against_footprint(None, self.footprint)

    def test_empty_geometry_is_rejected(self):
        geometry = Polygon()

        with self.assertRaises(ValueError):
            classify_geometry_against_footprint(
                geometry, self.footprint
            )

    def test_invalid_geometry_is_rejected(self):
        geometry = Polygon([
            (0, 0), (2, 2), (0, 2), (2, 0), (0, 0)
        ])

        with self.assertRaises(ValueError):
            classify_geometry_against_footprint(
                geometry, self.footprint
            )


if __name__ == "__main__":
    unittest.main()


class TestGeometryClipping(unittest.TestCase):

    def setUp(self):
        self.footprint = box(0, 0, 100, 100)

    def test_inside_geometry_is_preserved(self):
        geometry = box(10, 10, 40, 40)

        clipped = clip_geometry_to_footprint(
            geometry, self.footprint
        )

        self.assertEqual(clipped, geometry)

    def test_partial_geometry_is_clipped(self):
        geometry = box(80, 80, 120, 120)

        clipped = clip_geometry_to_footprint(
            geometry, self.footprint
        )

        self.assertTrue(clipped.equals(box(80, 80, 100, 100)))
        self.assertTrue(self.footprint.covers(clipped))

    def test_outside_geometry_returns_none(self):
        geometry = box(110, 110, 130, 130)

        clipped = clip_geometry_to_footprint(
            geometry, self.footprint
        )

        self.assertIsNone(clipped)

    def test_missing_geometry_is_rejected(self):
        with self.assertRaises(ValueError):
            clip_geometry_to_footprint(None, self.footprint)

    def test_invalid_geometry_is_rejected(self):
        geometry = Polygon([
            (0, 0), (2, 2), (0, 2), (2, 0), (0, 0)
        ])

        with self.assertRaises(ValueError):
            clip_geometry_to_footprint(
                geometry, self.footprint
            )
