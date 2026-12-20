import json
import unittest
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import shape


class TestJaipurStudyArea(unittest.TestCase):

    def test_study_area_matches_existing_raster_bounds(self):
        path = Path("data/study_area/jaipur_study_area.geojson")
        data = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(data["type"], "FeatureCollection")
        self.assertEqual(len(data["features"]), 1)

        feature = data["features"][0]
        geometry = shape(feature["geometry"])

        self.assertTrue(geometry.is_valid)
        self.assertFalse(geometry.is_empty)
        self.assertEqual(geometry.geom_type, "Polygon")

        to_utm = Transformer.from_crs(
            "EPSG:4326", "EPSG:32643", always_xy=True
        )
        projected_points = [
            to_utm.transform(x, y)
            for x, y in geometry.exterior.coords
        ]

        projected_bounds = (
            min(p[0] for p in projected_points),
            min(p[1] for p in projected_points),
            max(p[0] for p in projected_points),
            max(p[1] for p in projected_points),
        )

        expected = (571500.0, 2966500.0, 591500.0, 2988500.0)

        for actual, target in zip(projected_bounds, expected):
            self.assertAlmostEqual(actual, target, places=3)


if __name__ == "__main__":
    unittest.main()
