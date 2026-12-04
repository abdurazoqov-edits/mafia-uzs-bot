# ============================================================================
# Muallif / Yaratuvchi: Abdurazokov (https://t.me/incsuz)
# ============================================================================
"""Telegram handler routerlari."""
from .admin import router as admin_router
from .callbacks import router as callbacks_router
from .group import router as group_router
from .private import router as private_router
from .settings import router as settings_router

__all__ = [
    "private_router",
    "group_router",
    "callbacks_router",
    "settings_router",
    "admin_router",
]

__author__ = "Abdurazokov"
__source__ = "Yaratuvchi: Abdurazokov (https://t.me/incsuz)"

# ============================================================================
# © Abdurazokov (https://t.me/incsuz)
# ============================================================================
