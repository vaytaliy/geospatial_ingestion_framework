"""
Geographical grid utilities for splitting a search area into evenly-sized cells.
"""

import math


class GeoHelper:
    """Static helper methods for geographical calculations."""

    @staticmethod
    def get_bbox(lat, lon, radius_meters):
        """
        Compute a bounding box [min_lon, min_lat, max_lon, max_lat]
        centred on (lat, lon) with the given radius in meters.
        """
        R = 6378137  # Earth's radius in meters (WGS-84)
        d_lat = radius_meters / R
        d_lon = radius_meters / (R * math.cos(math.pi * lat / 180))

        return [
            lon - d_lon * 180 / math.pi,
            lat - d_lat * 180 / math.pi,
            lon + d_lon * 180 / math.pi,
            lat + d_lat * 180 / math.pi,
        ]

    @staticmethod
    def meters_to_degrees_lat(meters):
        """Convert meters to degrees of latitude."""
        R = 6378137
        return meters / R * 180 / math.pi

    @staticmethod
    def meters_to_degrees_lon(meters, lat):
        """Convert meters to degrees of longitude at a given latitude."""
        R = 6378137
        return meters / (R * math.cos(math.pi * lat / 180)) * 180 / math.pi


class GeoCell:
    """A single cell inside a GeoGrid."""

    def __init__(self, key, bounding_box, center_geo, height_meters, width_meters):
        self.key = key
        self.bounding_box = bounding_box
        self.center_geo = center_geo
        self.height_meters = height_meters
        self.width_meters = width_meters

    def __repr__(self):
        return (
            f"GeoCell(key={self.key!r}, center_geo={self.center_geo}, "
            f"bbox={self.bounding_box})"
        )


class GeoGrid:
    """
    Split a geographical area (centred on *lon*, *lat* with a given *radius*
    in meters) into 64 evenly-sized GeoCells.

    The grid consists of four 4×4 quadrants:
        TL  TR
        BL  BR

    Row 1 is the edge farthest from the centre, row 4 is the edge closest
    to the centre.  Column 1 is the edge farthest from the centre, column 4
    is the edge closest to the centre.
    """

    _QUADRANTS = ["TL", "TR", "BL", "BR"]
    _GRID_SIZE = 4  # 4 rows × 4 cols per quadrant

    def __init__(self, lon, lat, radius):
        self.lon = lon
        self.lat = lat
        self.radius = radius

        self.height_meters = radius * 2
        self.width_meters = radius * 2
        self.bounding_box = GeoHelper.get_bbox(lat, lon, radius)

        self.geocells = self._build_cells()

    def _build_cells(self):
        """Create all 64 GeoCell instances."""
        cells = []
        cell_size = self.radius / self._GRID_SIZE  # meters per cell

        # Pre-compute degree deltas at the centre latitude
        d_lat = GeoHelper.meters_to_degrees_lat(cell_size)
        d_lon = GeoHelper.meters_to_degrees_lon(cell_size, self.lat)

        for q in self._QUADRANTS:
            for row in range(1, self._GRID_SIZE + 1):
                for col in range(1, self._GRID_SIZE + 1):
                    key = f"{q}{row}{col}"

                    # Determine sign multipliers based on quadrant
                    lon_sign = -1 if q in ("TL", "BL") else 1
                    lat_sign = 1 if q in ("TL", "TR") else -1

                    # Column offset: col 1 is farthest from centre
                    col_offset = self._GRID_SIZE - col
                    # Row offset: row 1 is farthest from centre
                    row_offset = self._GRID_SIZE - row

                    # Cell edges in degrees relative to centre
                    # For left quadrants (TL, BL) lon decreases from centre
                    # For right quadrants (TR, BR) lon increases from centre
                    if lon_sign < 0:
                        max_lon_rel = lon_sign * col_offset * d_lon
                        min_lon_rel = lon_sign * (col_offset + 1) * d_lon
                    else:
                        min_lon_rel = lon_sign * col_offset * d_lon
                        max_lon_rel = lon_sign * (col_offset + 1) * d_lon

                    # For top quadrants (TL, TR) lat increases from centre
                    # For bottom quadrants (BL, BR) lat decreases from centre
                    if lat_sign > 0:
                        min_lat_rel = lat_sign * row_offset * d_lat
                        max_lat_rel = lat_sign * (row_offset + 1) * d_lat
                    else:
                        max_lat_rel = lat_sign * row_offset * d_lat
                        min_lat_rel = lat_sign * (row_offset + 1) * d_lat

                    min_lon = self.lon + min_lon_rel
                    max_lon = self.lon + max_lon_rel
                    min_lat = self.lat + min_lat_rel
                    max_lat = self.lat + max_lat_rel

                    bbox = [min_lon, min_lat, max_lon, max_lat]
                    center_geo = ((min_lon + max_lon) / 2, (min_lat + max_lat) / 2)

                    cell = GeoCell(
                        key=key,
                        bounding_box=bbox,
                        center_geo=center_geo,
                        height_meters=cell_size,
                        width_meters=cell_size,
                    )
                    cells.append(cell)

        return cells

    def __iter__(self):
        return iter(self.geocells)

    def __len__(self):
        return len(self.geocells)

    def __repr__(self):
        return (
            f"GeoGrid(lon={self.lon}, lat={self.lat}, radius={self.radius}, "
            f"cells={len(self.geocells)})"
        )
