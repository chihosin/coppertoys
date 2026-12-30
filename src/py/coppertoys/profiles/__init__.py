"""Create schematic starters and review explicitly selected profiles."""

from .board import BoardExport, export_profile
from .creation import SchematicStyle, init_profile, schematic_style
from .document import Profile, load_profile
from .intent import check_intent
from .placement import review_placement
from .planning import plan_pcb
from .process import compare_process
from .requirements import resolve_requirements
from .review import read_defaults, review_profile

__all__ = [
    "BoardExport",
    "Profile",
    "SchematicStyle",
    "check_intent",
    "check_sheets",
    "compare_process",
    "export_profile",
    "init_profile",
    "load_profile",
    "plan_pcb",
    "read_defaults",
    "resolve_requirements",
    "review_placement",
    "review_profile",
    "schematic_style",
]


def check_sheets(path, manifest, *, roles=None, preview=None):
    """Audit a saved schematic and optionally publish detached SVG previews."""
    from .sheets import check_sheets as check

    return check(path, manifest, roles=roles, preview=preview)
