"""Feature lanes: additional tracks built on :class:`~audioanalyzer.lanes.base.FeatureLane`.

Every lane in ``LANES`` appears below the built-in tracks, in this order. To add a lane: write the module
(e.g. ``lanes/my_feature.py``), import its class here and append it to ``LANES``. Guide: ``docs/neue_spur.md``.
"""
from __future__ import annotations

from .base import Curve, FeatureLane, LaneResult

LANES: list[type[FeatureLane]] = [
    # e.g.: ClipGapLane,
]

__all__ = ["LANES", "Curve", "FeatureLane", "LaneResult"]
