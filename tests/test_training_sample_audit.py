import unittest

import numpy as np
from affine import Affine
from shapely.geometry import Polygon, box

from training_sample_audit import count_usable_pixels
from spatial_grouping import assign_spatial_groups


class TestUsablePixelCount(unittest.TestCase):

    def setUp(self):
        self.geometry = box(0, 0, 3, 2)
        self.transform = Affine(1, 0, 0, 0, -1, 2)
        self.features = np.ones((2, 2, 3), dtype=np.float32)
        self.scl = np.array([[2, 7, 4], [4, 4, 4]], dtype=np.uint8)
        self.qa = np.ones((3, 2, 3), dtype=np.uint8)

    def count(self):
        return count_usable_pixels(
            self.geometry, self.features, self.scl,
            self.qa, self.transform, -9999.0,
        )

    def test_scl_2_is_retained_and_scl_7_excluded(self):
        self.assertEqual(self.count(), 5)

    def test_invalid_source_qa_pixel_is_excluded(self):
        self.qa[0, 0, 0] = 0
        self.assertEqual(self.count(), 4)

    def test_invalid_analysis_qa_pixel_is_excluded(self):
        self.qa[1, 1, 0] = 0
        self.assertEqual(self.count(), 4)

    def test_nodata_feature_pixel_is_excluded(self):
        self.features[0, 1, 1] = -9999.0
        self.assertEqual(self.count(), 4)

    def test_non_finite_feature_pixel_is_excluded(self):
        self.features[1, 1, 1] = np.nan
        self.assertEqual(self.count(), 4)

    def test_invalid_geometry_is_rejected(self):
        invalid = Polygon([
            (0, 0), (2, 2), (0, 2), (2, 0), (0, 0)
        ])
        with self.assertRaises(ValueError):
            count_usable_pixels(
                invalid, self.features, self.scl,
                self.qa, self.transform,
            )

    def test_mismatched_raster_shapes_are_rejected(self):
        with self.assertRaises(ValueError):
            count_usable_pixels(
                self.geometry, self.features,
                self.scl[:, :2], self.qa,
                self.transform,
            )


class TestSpatialGrouping(unittest.TestCase):

    def test_nearby_polygons_share_group(self):
        geometries = [
            box(0, 0, 10, 10),
            box(20, 0, 30, 10),
            box(5000, 0, 5010, 10),
        ]
        groups = assign_spatial_groups(geometries, distance_m=1000)
        self.assertEqual(groups[0], groups[1])
        self.assertNotEqual(groups[0], groups[2])

    def test_connected_groups_are_transitive(self):
        geometries = [
            box(0, 0, 10, 10),
            box(900, 0, 910, 10),
            box(1800, 0, 1810, 10),
        ]
        groups = assign_spatial_groups(geometries, distance_m=1000)
        self.assertEqual(groups, [1, 1, 1])

    def test_empty_input_returns_empty_groups(self):
        self.assertEqual(assign_spatial_groups([]), [])

    def test_non_positive_distance_is_rejected(self):
        with self.assertRaises(ValueError):
            assign_spatial_groups([box(0, 0, 1, 1)], 0)

    def test_invalid_geometry_is_rejected(self):
        invalid = Polygon([
            (0, 0), (2, 2), (0, 2), (2, 0), (0, 0)
        ])
        with self.assertRaises(ValueError):
            assign_spatial_groups([invalid])


if __name__ == "__main__":
    unittest.main()
