"""Plan explicit, row-preserving mappings. Never infer a selector from a name."""

from copy import deepcopy

from .references import fingerprint

_RULES = frozenset(
    {
        "Safe Spacing",
        "Copper Safe Spacing",
        "Plane Safe Spacing",
        "Track",
        "Net Length Range",
        "Net Length Tolerance",
        "Blind/Buried Via",
        "Via Size",
        "Plane Zone",
        "Copper Zone",
        "Solder Mask Expansion",
        "Paste Mask Expansion",
        "Creepage Distance",
    }
)


def _pair(names):
    if (
        not isinstance(names, list)
        or len(names) != 2
        or not all(isinstance(n, str) and n.strip() for n in names)
        or names[0] == names[1]
    ):
        raise ValueError("Expected two distinct net names")
    return tuple(names)


def _index(scope, rows):
    lookup = {}
    identities = set()
    ids = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise TypeError("Expected an assignment row")
        key = row.get("id")
        if "id" in row:
            if not isinstance(key, str) or not key or key in ids:
                raise ValueError("Duplicate or missing selector ID")
            ids.add(key)
        if scope == "net_by_net":
            identity = frozenset(_pair(row.get("pair")))
        elif scope == "net":
            identity = row.get("name")
            if not isinstance(identity, str) or not identity.strip():
                raise ValueError("Missing net name")
        else:
            identity = key
        if not identity or identity in identities:
            raise ValueError("Missing or ambiguous assignment identity")
        identities.add(identity)
        lookup[fingerprint(row)] = index
    return lookup


def map_assignments(scope, source, target, mapping, definitions):
    """Map normalized rows by reviewed full-row fingerprints and explicit rule bindings."""
    if scope not in ("net", "net_by_net", "region"):
        raise ValueError("Select one assignment scope")
    a, b = _index(scope, source), _index(scope, target)
    used = set()
    result = deepcopy(target)
    changes = []
    for record in mapping:
        keys = {"source", "target", "rules"}
        if scope == "net_by_net":
            keys.update(("source_pair", "pair"))
        if (
            set(record) != keys
            or not isinstance(record["rules"], dict)
            or not record["rules"]
        ):
            raise ValueError("Specify only the reviewed mapping and bindings")
        left, right = record["source"], record["target"]
        if left not in a or right not in b or right in used:
            raise ValueError("Unknown or repeated mapping")
        used.add(right)
        old = source[a[left]]
        row = result[b[right]]
        if scope == "net" and (old.get("type") != "net" or row.get("type") != "net"):
            raise ValueError("Unverified class membership")
        if scope == "region":
            if (
                type(old.get("priority")) is not int
                or type(row.get("priority")) is not int
                or old["priority"] != row["priority"]
            ):
                raise ValueError("Unverified region precedence")
            if len(source) != 1 or len(target) != 1:
                raise ValueError("Unverified region overlap")
        if scope == "net_by_net" and (
            _pair(record["source_pair"]) != _pair(old["pair"])
            or _pair(record["pair"]) != _pair(row["pair"])
        ):
            raise ValueError("Unverified ordered pair")
        for field, assignment in record["rules"].items():
            if (
                field not in _RULES
                or scope == "net_by_net"
                and field not in ("Safe Spacing", "Creepage Distance")
                or not isinstance(assignment, dict)
                or set(assignment) != {"from", "to"}
                or not all(isinstance(v, str) and v for v in assignment.values())
                or field not in definitions
                or isinstance(definitions[field], str)
                or field not in row
                or field not in old
                or assignment["from"] != old[field]
                or assignment["to"] not in definitions[field]
            ):
                raise ValueError("Unknown definition or changed binding")
            if row[field] != assignment["to"]:
                changes.append(
                    {
                        "scope": scope,
                        "target": right,
                        "field": field,
                        "before": row[field],
                        "after": assignment["to"],
                    }
                )
                row[field] = assignment["to"]
    return {
        "rows": result,
        "changes": changes,
        "eligible": False,
        "reason": "Scope needs an independent native round trip",
    }
