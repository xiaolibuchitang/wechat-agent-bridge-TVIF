"""Resolve a human-friendly target name to a WeChat username (wxid).

Resolution order: alias -> exact display name -> username -> pinyin initials ->
unique substring. Ambiguity is an error, never a guess: sending a
message to the wrong person is worse than not sending it.
"""
from __future__ import annotations

import json
from pathlib import Path


class TargetNotFound(LookupError):
    pass


class AmbiguousTarget(LookupError):
    pass


def load_json(path, default):
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


class ContactBook:
    def __init__(self, contacts, aliases=None):
        self.contacts = contacts
        self.aliases = aliases or {}

    @classmethod
    def from_files(cls, contacts_path="contacts.json", aliases_path="aliases.json"):
        return cls(load_json(contacts_path, []), load_json(aliases_path, {}))

    def resolve(self, target):
        if not isinstance(target, str) or not target.strip():
            raise TargetNotFound("Target contact identifier cannot be empty")
        query = target.strip()
        name = self.aliases.get(query, query)

        for key in ("displayName", "username"):
            hits = [c for c in self.contacts if c.get(key) == name]
            if len(hits) == 1:
                return hits[0]
            if len(hits) > 1:
                raise AmbiguousTarget(f"{query!r} matches {len(hits)} contacts")

        hits = [c for c in self.contacts if c.get("initials") == query]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            names = ", ".join(c.get("displayName", "?") for c in hits)
            raise AmbiguousTarget(f"Initials {query!r} match: {names}")

        hits = [c for c in self.contacts if name in c.get("displayName", "")]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            names = ", ".join(c.get("displayName", "?") for c in hits)
            raise AmbiguousTarget(f"{query!r} matches: {names}")

        raise TargetNotFound(f"No contact matches {query!r}")
