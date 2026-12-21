import unittest

import candidate_sampling_config as config


class TestCandidateSamplingConfig(unittest.TestCase):

    def test_candidate_target_is_within_planned_range(self):
        self.assertGreaterEqual(config.TARGET_CANDIDATE_COUNT, 220)
        self.assertLessEqual(config.TARGET_CANDIDATE_COUNT, 275)

    def test_minimum_zone_overlap_threshold(self):
        self.assertEqual(config.MIN_ZONE_OVERLAP_KM2, 10.0)

    def test_random_seed_is_fixed(self):
        self.assertEqual(config.RANDOM_SEED, 42)

    def test_four_candidate_review_classes_are_defined(self):
        self.assertEqual(
            config.CANDIDATE_CLASSES,
            ("water", "vegetation", "built_up", "barren"),
        )

    def test_existing_input_paths_are_defined(self):
        self.assertEqual(
            config.PLANNING_ZONES_PATH.as_posix(),
            "data/study_area/jaipur_planning_zones.geojson",
        )
        self.assertEqual(
            config.STUDY_AREA_PATH.as_posix(),
            "data/study_area/jaipur_study_area.geojson",
        )


if __name__ == "__main__":
    unittest.main()
