"""
PBMS Tracker — Main Pages Package
Exports DashboardPage, CatalogPage, and SettingsPage.
"""

from .catalog_page import CatalogPage
from .dashboard_page import DashboardPage
from .settings_page import SettingsPage

__all__ = [
    "DashboardPage",
    "CatalogPage",
    "SettingsPage",
]
