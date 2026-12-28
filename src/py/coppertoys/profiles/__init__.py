"""Read and review explicitly selected design profiles."""

from .board import BoardExport, export_profile
from .document import Profile, load_profile
from .intent import check_intent
from .review import read_defaults, review_profile

__all__ = [
    "BoardExport",
    "Profile",
    "check_intent",
    "check_sheets",
    "export_profile",
    "load_profile",
    "read_defaults",
    "review_profile",
]


def check_sheets(path, manifest, *, roles=None, preview=None):
    """Audit a saved schematic and optionally publish detached SVG previews."""
    from .sheets import check_sheets as check

    return check(path, manifest, roles=roles, preview=preview)
