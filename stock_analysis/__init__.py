"""
High-level API for computing A-share financial metrics using free data sources.
"""

from .data_sources import resolve_stock
from .metrics import compute_metrics

__all__ = ["resolve_stock", "compute_metrics"]
