"""Unit tests for data.geo_grid module."""

import math
import unittest

from data.geo_grid import GeoCell, GeoGrid, GeoHelper


class TestGeoHelper(unittest.TestCase):
    """Tests for the GeoHelper static utility class."""

    def test_get_bbox_returns_four_floats(self):
        bbox = GeoHelper.get_bbox(lat=52.52, lon=13.405, radius_meters=1000)
        self.assertIsInstance(bbox, list)
        self.assertEqual(len(bbox), 4)
        for val in bbox:
            self.assertIsInstance(val, float)

    def test_get_bbox_is_symmetric_around_center(self):
        lat, lon = 52.52, 13.405
        radius = 1000
        bbox = GeoHelper.get_bbox(lat, lon, radius)
        min_lon, min_lat, max_lon, max_lat = bbox

        centre_lon = (min_lon + max_lon) / 2
        centre_lat = (min_lat + max_lat) / 2

        self.assertAlmostEqual(centre_lon, lon, places=10)
        self.assertAlmostEqual(centre_lat, lat, places=10)

    def test_get_bbox_width_greater_than_height(self):
        """At non-equatorial latitudes lon span > lat span for same meter distance."""
        bbox = GeoHelper.get_bbox(lat=60.0, lon=0.0, radius_meters=1000)
        min_lon, min_lat, max_lon, max_lat = bbox
        lon_span = max_lon - min_lon
        lat_span = max_lat - min_lat
        self.assertGreater(lon_span, lat_span)

    def test_meters_to_degrees_lat_consistency(self):
        """Converting meters to degrees and back should be roughly consistent."""
        meters = 250
        deg = GeoHelper.meters_to_degrees_lat(meters)
        R = 6378137
        back_meters = deg / 180 * math.pi * R
        self.assertAlmostEqual(back_meters, meters, places=5)

    def test_meters_to_degrees_lon_at_equator(self):
        """At equator, lon and lat degrees should be nearly equal for same meters."""
        meters = 1000
        d_lat = GeoHelper.meters_to_degrees_lat(meters)
        d_lon = GeoHelper.meters_to_degrees_lon(meters, lat=0.0)
        self.assertAlmostEqual(d_lat, d_lon, places=10)


class TestGeoCell(unittest.TestCase):
    """Tests for the GeoCell data class."""

    def test_attributes_set_correctly(self):
        cell = GeoCell(
            key="TL11",
            bounding_box=[1.0, 2.0, 3.0, 4.0],
            center_geo=(2.0, 3.0),
            height_meters=250.0,
            width_meters=250.0,
        )
        self.assertEqual(cell.key, "TL11")
        self.assertEqual(cell.bounding_box, [1.0, 2.0, 3.0, 4.0])
        self.assertEqual(cell.center_geo, (2.0, 3.0))
        self.assertEqual(cell.height_meters, 250.0)
        self.assertEqual(cell.width_meters, 250.0)

    def test_repr_contains_key(self):
        cell = GeoCell(
            key="BR44",
            bounding_box=[0.0, 0.0, 1.0, 1.0],
            center_geo=(0.5, 0.5),
            height_meters=100.0,
            width_meters=100.0,
        )
        self.assertIn("BR44", repr(cell))


class TestGeoGrid(unittest.TestCase):
    """Tests for the GeoGrid class."""

    @classmethod
    def setUpClass(cls):
        cls.lon = 13.4050
        cls.lat = 52.5200
        cls.radius = 1000
        cls.gg = GeoGrid(lon=cls.lon, lat=cls.lat, radius=cls.radius)

    # --- Basic properties ---

    def test_has_correct_dimensions(self):
        self.assertEqual(self.gg.height_meters, self.radius * 2)
        self.assertEqual(self.gg.width_meters, self.radius * 2)

    def test_has_64_cells(self):
        self.assertEqual(len(self.gg.geocells), 64)
        self.assertEqual(len(self.gg), 64)

    def test_all_keys_unique(self):
        keys = [c.key for c in self.gg]
        self.assertEqual(len(keys), len(set(keys)))

    def test_expected_keys_present(self):
        expected = []
        for q in ["TL", "TR", "BL", "BR"]:
            for row in range(1, 5):
                for col in range(1, 5):
                    expected.append(f"{q}{row}{col}")
        actual = sorted(c.key for c in self.gg)
        self.assertEqual(actual, sorted(expected))

    def test_iterable(self):
        cells = list(self.gg)
        self.assertEqual(len(cells), 64)
        self.assertIsInstance(cells[0], GeoCell)

    # --- Bounding box consistency ---

    def test_grid_bbox_matches_outer_cell_extents(self):
        min_lon = min(c.bounding_box[0] for c in self.gg.geocells)
        min_lat = min(c.bounding_box[1] for c in self.gg.geocells)
        max_lon = max(c.bounding_box[2] for c in self.gg.geocells)
        max_lat = max(c.bounding_box[3] for c in self.gg.geocells)

        self.assertAlmostEqual(min_lon, self.gg.bounding_box[0], places=10)
        self.assertAlmostEqual(min_lat, self.gg.bounding_box[1], places=10)
        self.assertAlmostEqual(max_lon, self.gg.bounding_box[2], places=10)
        self.assertAlmostEqual(max_lat, self.gg.bounding_box[3], places=10)

    def test_grid_bbox_center_matches_input(self):
        min_lon, min_lat, max_lon, max_lat = self.gg.bounding_box
        centre_lon = (min_lon + max_lon) / 2
        centre_lat = (min_lat + max_lat) / 2
        self.assertAlmostEqual(centre_lon, self.lon, places=10)
        self.assertAlmostEqual(centre_lat, self.lat, places=10)

    # --- Cell size ---

    def test_each_cell_is_250m_for_radius_1000(self):
        expected_size = self.radius / 4
        for cell in self.gg:
            self.assertAlmostEqual(
                cell.height_meters, expected_size,
                msg=f"{cell.key} height mismatch"
            )
            self.assertAlmostEqual(
                cell.width_meters, expected_size,
                msg=f"{cell.key} width mismatch"
            )

    # --- Internal adjacencies (within quadrants) ---

    def test_horizontal_adjacencies_left_quadrants(self):
        """TL/BL: col increases toward centre (left to right)."""
        for q in ("TL", "BL"):
            for row in range(1, 5):
                for col in range(1, 4):
                    left = self._cell(f"{q}{row}{col}")
                    right = self._cell(f"{q}{row}{col + 1}")
                    self.assertAlmostEqual(
                        left.bounding_box[2], right.bounding_box[0], places=10,
                        msg=f"{left.key} max_lon != {right.key} min_lon"
                    )

    def test_horizontal_adjacencies_right_quadrants(self):
        """TR/BR: col decreases toward centre (right to left visually)."""
        for q in ("TR", "BR"):
            for row in range(1, 5):
                for col in range(1, 4):
                    left = self._cell(f"{q}{row}{col + 1}")
                    right = self._cell(f"{q}{row}{col}")
                    self.assertAlmostEqual(
                        left.bounding_box[2], right.bounding_box[0], places=10,
                        msg=f"{left.key} max_lon != {right.key} min_lon"
                    )

    def test_vertical_adjacencies_top_quadrants(self):
        """TL/TR: row increases toward centre (southward)."""
        for q in ("TL", "TR"):
            for col in range(1, 5):
                for row in range(1, 4):
                    upper = self._cell(f"{q}{row}{col}")
                    lower = self._cell(f"{q}{row + 1}{col}")
                    self.assertAlmostEqual(
                        lower.bounding_box[3], upper.bounding_box[1], places=10,
                        msg=f"{lower.key} max_lat != {upper.key} min_lat"
                    )

    def test_vertical_adjacencies_bottom_quadrants(self):
        """BL/BR: row increases toward centre (northward)."""
        for q in ("BL", "BR"):
            for col in range(1, 5):
                for row in range(1, 4):
                    upper = self._cell(f"{q}{row + 1}{col}")
                    lower = self._cell(f"{q}{row}{col}")
                    self.assertAlmostEqual(
                        lower.bounding_box[3], upper.bounding_box[1], places=10,
                        msg=f"{lower.key} max_lat != {upper.key} min_lat"
                    )

    # --- Cross-quadrant adjacencies at centre lines ---

    def test_tl_tr_adjacency_at_centre(self):
        for row in range(1, 5):
            tl = self._cell(f"TL{row}4")
            tr = self._cell(f"TR{row}4")
            self.assertAlmostEqual(
                tl.bounding_box[2], tr.bounding_box[0], places=10,
                msg=f"TL{row}4 max_lon != TR{row}4 min_lon"
            )

    def test_bl_br_adjacency_at_centre(self):
        for row in range(1, 5):
            bl = self._cell(f"BL{row}4")
            br = self._cell(f"BR{row}4")
            self.assertAlmostEqual(
                bl.bounding_box[2], br.bounding_box[0], places=10,
                msg=f"BL{row}4 max_lon != BR{row}4 min_lon"
            )

    def test_tl_bl_adjacency_at_centre(self):
        for col in range(1, 5):
            tl = self._cell(f"TL4{col}")
            bl = self._cell(f"BL4{col}")
            self.assertAlmostEqual(
                tl.bounding_box[1], bl.bounding_box[3], places=10,
                msg=f"TL4{col} min_lat != BL4{col} max_lat"
            )

    def test_tr_br_adjacency_at_centre(self):
        for col in range(1, 5):
            tr = self._cell(f"TR4{col}")
            br = self._cell(f"BR4{col}")
            self.assertAlmostEqual(
                tr.bounding_box[1], br.bounding_box[3], places=10,
                msg=f"TR4{col} min_lat != BR4{col} max_lat"
            )

    # --- Corner cells touch the centre ---

    def test_inner_corner_cells_touch_centre(self):
        tl44 = self._cell("TL44")
        tr44 = self._cell("TR44")
        bl44 = self._cell("BL44")
        br44 = self._cell("BR44")

        self.assertAlmostEqual(tl44.bounding_box[2], self.lon, places=10)
        self.assertAlmostEqual(tl44.bounding_box[1], self.lat, places=10)

        self.assertAlmostEqual(tr44.bounding_box[0], self.lon, places=10)
        self.assertAlmostEqual(tr44.bounding_box[1], self.lat, places=10)

        self.assertAlmostEqual(bl44.bounding_box[2], self.lon, places=10)
        self.assertAlmostEqual(bl44.bounding_box[3], self.lat, places=10)

        self.assertAlmostEqual(br44.bounding_box[0], self.lon, places=10)
        self.assertAlmostEqual(br44.bounding_box[3], self.lat, places=10)

    # --- Helper ---

    def _cell(self, key):
        for c in self.gg.geocells:
            if c.key == key:
                return c
        self.fail(f"Cell {key!r} not found")


class TestGeoGridDifferentRadius(unittest.TestCase):
    """Tests with a non-default radius to ensure generality."""

    def test_radius_2000_produces_500m_cells(self):
        gg = GeoGrid(lon=0.0, lat=0.0, radius=2000)
        expected_size = 500.0
        for cell in gg:
            self.assertAlmostEqual(cell.height_meters, expected_size)
            self.assertAlmostEqual(cell.width_meters, expected_size)
        self.assertEqual(len(gg), 64)

    def test_radius_500_produces_125m_cells(self):
        gg = GeoGrid(lon=0.0, lat=0.0, radius=500)
        expected_size = 125.0
        for cell in gg:
            self.assertAlmostEqual(cell.height_meters, expected_size)
            self.assertAlmostEqual(cell.width_meters, expected_size)
        self.assertEqual(len(gg), 64)


if __name__ == "__main__":
    unittest.main()
