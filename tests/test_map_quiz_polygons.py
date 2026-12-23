import unittest

from app import geo_shapes


class MapQuizPolygonsTestCase(unittest.TestCase):
    def test_natural_earth_polygons_loaded(self):
        self.assertTrue(geo_shapes.has_polygon('USA'))
        self.assertTrue(geo_shapes.has_polygon('FRA'))  # tests ADM0_A3 fallback for -99!
        self.assertTrue(geo_shapes.has_polygon('AUS'))

    def test_point_in_country_alaska_and_mainland_usa(self):
        # Mainland USA (Kansas)
        r_main = geo_shapes.evaluate_map_guess('USA', 39.0, -98.0)
        self.assertTrue(r_main['inside'])
        self.assertEqual(r_main['distance_km'], 0)
        # Alaska (far from centroid, still inside USA!)
        r_ak = geo_shapes.evaluate_map_guess('USA', 64.2, -149.5)
        self.assertTrue(r_ak['inside'])
        self.assertEqual(r_ak['distance_km'], 0)

    def test_wrong_country_returns_outside_with_border_distance(self):
        # Sydney-ish click while target is France
        res = geo_shapes.evaluate_map_guess('FRA', -33.86, 151.2)
        self.assertFalse(res['inside'])
        self.assertGreater(res['distance_km'], 10000)


if __name__ == '__main__':
    unittest.main()
