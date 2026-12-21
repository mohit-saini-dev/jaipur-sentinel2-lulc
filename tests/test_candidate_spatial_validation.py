import unittest

import geopandas as gpd
from shapely.geometry import Point

from candidate_spatial_validation import validate_candidate_spacing


class TestCandidateSpatialValidation(unittest.TestCase):

    def make_candidates(self, coordinates):
        return gpd.GeoDataFrame(
            {
                "candidate_id": [
                    f"C{index + 1:03d}"
                    for index in range(len(coordinates))
                ],
                "geometry": [
                    Point(x, y) for x, y in coordinates
                ],
            },
            crs="EPSG:32643",
        )

    def test_reports_nearest_neighbor_distances(self):
        candidates = self.make_candidates([
            (500000, 3000000),
            (500200, 3000000),
            (501000, 3000000),
        ])

        result = validate_candidate_spacing(candidates, 100)

        self.assertEqual(result["candidate_count"], 3)
        self.assertAlmostEqual(result["minimum_distance_m"], 200)
        self.assertEqual(result["flagged_count"], 0)

    def test_flags_candidates_below_threshold(self):
        candidates = self.make_candidates([
            (500000, 3000000),
            (500050, 3000000),
            (501000, 3000000),
        ])

        result = validate_candidate_spacing(candidates, 100)

        self.assertEqual(result["flagged_count"], 2)
        self.assertEqual(
            set(result["flagged_candidate_ids"]),
            {"C001", "C002"},
        )

    def test_rejects_non_positive_threshold(self):
        candidates = self.make_candidates([(500000, 3000000)])

        with self.assertRaises(ValueError):
            validate_candidate_spacing(candidates, 0)

    def test_rejects_missing_crs(self):
        candidates = self.make_candidates([(500000, 3000000)])
        candidates = candidates.set_crs(None, allow_override=True)

        with self.assertRaises(ValueError):
            validate_candidate_spacing(candidates)

    def test_single_candidate_has_no_neighbor_distance(self):
        candidates = self.make_candidates([(500000, 3000000)])

        result = validate_candidate_spacing(candidates)

        self.assertIsNone(result["minimum_distance_m"])
        self.assertEqual(result["flagged_count"], 0)


if __name__ == "__main__":
    unittest.main()
