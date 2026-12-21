import unittest

from candidate_sampling import allocate_candidates, sample_points
from shapely.geometry import box


class TestCandidateSampling(unittest.TestCase):

    def test_allocation_matches_target(self):
        areas = {"01": 50, "02": 30, "03": 20}
        result = allocate_candidates(areas, 100)

        self.assertEqual(sum(result.values()), 100)
        self.assertTrue(all(value >= 1 for value in result.values()))

    def test_allocation_includes_every_zone(self):
        areas = {"01": 90, "02": 5, "03": 5}
        result = allocate_candidates(areas, 20)

        self.assertEqual(set(result), set(areas))
        self.assertTrue(all(value >= 1 for value in result.values()))

    def test_rejects_target_smaller_than_zone_count(self):
        with self.assertRaises(ValueError):
            allocate_candidates({"01": 10, "02": 10}, 1)

    def test_sampling_points_stay_inside_polygon(self):
        polygon = box(0, 0, 10, 10)
        points = sample_points(polygon, 25, __import__("numpy").random.default_rng(42))

        self.assertEqual(len(points), 25)
        self.assertTrue(all(polygon.contains(point) for point in points))


if __name__ == "__main__":
    unittest.main()
