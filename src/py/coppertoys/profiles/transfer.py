"""Shared checks for private, single-scope qualification trials."""

from pathlib import Path

from ..eprj3 import tree_inventory


def destination_for(destination, project, profile):
    path = Path(destination)
    dest = path.resolve()
    if (
        ".." in path.parts
        or path.is_symlink()
        or path.parent.is_symlink()
        or dest.exists()
        or not dest.parent.is_dir()
        or dest.is_relative_to(project.manifest.parent)
        or dest.is_relative_to(
            profile.path if profile.path.is_dir() else profile.path.parent
        )
    ):
        raise ValueError("Choose a new directory outside the project and profile")
    return dest


def check_inputs(project, profile, build, client):
    profile.verify()
    if not build or client._desktop.version != build:
        raise ValueError("Client build changed")
    if tree_inventory(project.manifest.parent)[0] != project.files:
        raise ValueError("Project changed during transfer")
