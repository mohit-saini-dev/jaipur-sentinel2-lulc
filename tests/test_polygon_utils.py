import unittest

from shapely.geometry import LineString, MultiPolygon, Polygon, box

from polygon_utils import prepare_polygon_geometry


class TestPreparePolygonGeometry(unittest.TestCase):

    def test_valid_polygon_is_preserved(self):
        polygon = box(0, 0, 10, 10)

        result = prepare_polygon_geometry(polygon)

        self.assertEqual(result, polygon)
        self.assertTrue(result.is_valid)

    def test_valid_multipolygon_is_preserved(self):
        polygon = MultiPolygon([
            box(0, 0, 5, 5),
            box(10, 10, 15, 15),
        ])

        result = prepare_polygon_geometry(polygon)

        self.assertEqual(result, polygon)
        self.assertTrue(result.is_valid)

    def test_invalid_polygon_is_repaired(self):
        polygon = Polygon([
            (0, 0), (2, 2), (0, 2), (2, 0), (0, 0)
        ])

        self.assertFalse(polygon.is_valid)

        result = prepare_polygon_geometry(polygon)

        self.assertIsNotNone(result)
        self.assertTrue(result.is_valid)
        self.assertIn(result.geom_type, ("Polygon", "MultiPolygon"))

    def test_empty_geometry_is_rejected(self):
        self.assertIsNone(
            prepare_polygon_geometry(Polygon())
        )

    def test_none_geometry_is_rejected(self):
        self.assertIsNone(prepare_polygon_geometry(None))

    def test_non_polygon_geometry_is_rejected(self):
        line = LineString([(0, 0), (1, 1)])

        self.assertIsNone(prepare_polygon_geometry(line))


if __name__ == "__main__":
    unittest.main()
