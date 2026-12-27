"""
app/figures/__init__.py — Visualizations package
One module per chart.
"""

from .world_map import create_world_map
from .monthly_trend import create_monthly_trend
from .category_heatmap import create_category_view
from .discount_scatter import create_discount_scatter
from .delivery_rate import create_delivery_rate

__all__ = [
    "create_world_map",
    "create_monthly_trend",
    "create_category_view",
    "create_discount_scatter",
    "create_delivery_rate",
]
