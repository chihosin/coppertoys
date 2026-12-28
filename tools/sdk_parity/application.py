"""Compatibility entry point for the installed inspection module."""

from coppertoys.inspection import encode, inspect_bundle, main, measure, parse

__all__ = ["encode", "inspect_bundle", "main", "measure", "parse"]

if __name__ == "__main__":
    raise SystemExit(main())
