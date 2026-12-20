"""Geospatial utility functions."""

import numpy as np
import pandas as pd


def generate_grid_bounds(mines, padding_deg=0.05):
    """Generate spatial grid bounds around a set of mine coordinates."""
    lats = [m["lat"] for m in mines.values()]
    lons = [m["lon"] for m in mines.values()]
    return {
        "min_lat": min(lats) - padding_deg,
        "max_lat": max(lats) + padding_deg,
        "min_lon": min(lons) - padding_deg,
        "max_lon": max(lons) + padding_deg,
    }


def haversine_distance(lat1, lon1, lat2, lon2):
    """Calculate great-circle distance between two points in km."""
    R = 6371.0  # Earth radius in km
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return 2 * R * np.arcsin(np.sqrt(a))


def compute_distance_to_points(lats, lons, ref_lats, ref_lons):
    """Compute minimum distance from each point to a set of reference points."""
    n = len(lats)
    ref_lats = np.array(ref_lats)
    ref_lons = np.array(ref_lons)
    result = np.zeros(n)
    for i in range(n):
        dists = haversine_distance(lats[i], lons[i], ref_lats, ref_lons)
        result[i] = dists.min()
    return result
