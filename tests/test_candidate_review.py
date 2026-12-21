import unittest

import geopandas as gpd
from shapely.geometry import Point

from candidate_review import prepare_review_template


class TestCandidateReview(unittest.TestCase):

    def make_candidates(self):
        return gpd.GeoDataFrame(
            {
                "candidate_id": ["C001", "C002", "C003"],
                "candidate_class": ["unassigned"] * 3,
                "geometry": [
                    Point(500000, 3000000),
                    Point(500050, 3000000),
                    Point(501000, 3000000),
                ],
            },
            crs="EPSG:32643",
        )

    def test_all_candidates_start_pending_and_unassigned(self):
        result = prepare_review_template(self.make_candidates())

        self.assertTrue((result["review_status"] == "pending").all())
        self.assertTrue((result["reviewed_class"] == "unassigned").all())
        self.assertTrue((result["candidate_class"] == "unassigned").all())

    def test_close_candidates_are_flagged_for_review(self):
        result = prepare_review_template(self.make_candidates())

        flagged = set(
            result.loc[result["spacing_flag"], "candidate_id"]
        )
        self.assertEqual(flagged, {"C001", "C002"})

    def test_review_fields_are_created(self):
        result = prepare_review_template(self.make_candidates())

        expected = {
            "evidence_note",
            "imagery_reference",
            "spacing_flag",
            "review_priority",
        }
        self.assertTrue(expected.issubset(result.columns))

    def test_original_candidates_are_not_modified(self):
        original = self.make_candidates()
        original_columns = original.columns.tolist()

        prepare_review_template(original)

        self.assertEqual(original.columns.tolist(), original_columns)

    def test_duplicate_candidate_ids_are_rejected(self):
        candidates = self.make_candidates()
        candidates.loc[1, "candidate_id"] = "C001"

        with self.assertRaises(ValueError):
            prepare_review_template(candidates)


if __name__ == "__main__":
    unittest.main()
