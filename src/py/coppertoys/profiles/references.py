"""Bound local reads and bind identities to the exact content read."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path

from ..eprj3 import decode


def fingerprint(value):
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def _stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


class Inputs:
    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)
        self.contents = {}
        self.hashes = {}
        self.stamps = {}
        self.identities = set()
        self.remaining = 24 * 1024 * 1024

    def _file(self, name):
        path = self.root
        for part in name.split("/"):
            if part in ("", ".", "..") or re.search(r"[\\:%?\x00-\x20]", part):
                raise ValueError(f"Unsafe profile reference {name!r}")
            path /= part
            if path.is_symlink():
                raise ValueError(f"Linked profile input {name}")
        if not path.resolve(strict=True).is_relative_to(self.root) or not stat.S_ISREG(
            path.stat().st_mode
        ):
            raise ValueError(f"Invalid profile input {name}")
        return path

    def read(self, name):
        if name not in self.contents:
            if len(self.contents) >= 64:
                raise ValueError("Too many profile files")
            try:
                path = self._file(name)
                stamp = _stamp(path.stat())
                if stamp[:2] in self.identities:
                    raise ValueError(f"Ambiguous alias for profile input {name}")
                self.identities.add(stamp[:2])
                limit = min(
                    self.remaining,
                    512 * 1024 if name.lower().endswith(".md") else 12 * 1024 * 1024,
                )
                if stamp[2] > limit:
                    raise ValueError(f"Oversized profile input {name}")
                with path.open("rb") as stream:
                    if _stamp(os.fstat(stream.fileno())) != stamp:
                        raise ValueError(f"Swapped input {name}")
                    raw = stream.read(limit + 1)
                if len(raw) != stamp[2]:
                    raise ValueError(f"Changed input {name}")
                self.remaining -= len(raw)
                self.stamps[name] = stamp
                self.hashes[name] = hashlib.sha256(raw).hexdigest()
                self.contents[name] = raw
            except OSError as exc:
                raise ValueError(f"Cannot read {name}: {exc}") from exc
        return self.contents[name]

    def json(self, name):
        try:
            data = decode(self.read(name).decode("utf-8-sig"))
            if not isinstance(data, dict):
                raise TypeError("Expected an object")
            return data
        except (TypeError, ValueError, RecursionError) as exc:
            raise ValueError(f"{name}: {exc}") from exc

    def finish(self):
        for name, stamp in self.stamps.items():
            if _stamp(self._file(name).stat()) != stamp:
                raise ValueError(f"Swapped input {name}")
        return fingerprint(self.hashes)
