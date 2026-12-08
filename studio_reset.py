#!/usr/bin/env python3
"""Offline set-reset planner from manually recorded planar offsets."""

import argparse
import heapq
import json
import re
import sys
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path

IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
MAX_BYTES = 2_000_000


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate field: {key}")
        obj[key] = value
    return obj


def reject_constant(value):
    raise ValueError(f"unsupported number: {value}")


def read(path):
    with Path(path).open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError(f"{path}: input exceeds {MAX_BYTES} bytes")
    return json.loads(raw.decode("utf-8"), parse_float=Decimal,
                      parse_constant=reject_constant, object_pairs_hook=unique_object)


def fields(value, required, where):
    if type(value) is not dict or set(value) != set(required):
        raise ValueError(f"{where}: expected fields {', '.join(required)}")


def identifier(s, where):
    if type(s) is not str or not IDENT.fullmatch(s):
        raise ValueError(f"{where}: expected a short identifier")
    return s


def number(v, where):
    if type(v) not in (int, Decimal):
        raise ValueError(f"{where}: expected a number")
    v = Decimal(v)
    if not v.is_finite() or abs(v) > 100_000 or v.as_tuple().exponent < -3:
        raise ValueError(f"{where}: use up to 3 decimal places and magnitude ≤ 100000")
    return Decimal(0) if not v else v


def coords(value, where):
    if type(value) is not list or len(value) != 2:
        raise ValueError(f"{where}: expected [x, y] in centimeters")
    return tuple(number(v, where) for v in value)


def indexed(value, where):
    if type(value) is not list or len(value) > 1500:
        raise ValueError(f"{where}: expected a list of at most 1500 records")
    out = {}
    for row in value:
        if type(row) is not dict:
            raise ValueError(f"{where}: expected a record")
        key = identifier(row.get("id"), where)
        if key in out:
            raise ValueError(f"{where}: duplicate ID {key}")
        out[key] = row
    return out


def order_items(items):
    children = {key: [] for key in items}
    degree = {}
    heap = []
    for key, item in items.items():
        deps = item["after"]
        degree[key] = len(deps)
        if not deps:
            heapq.heappush(heap, (item["priority"], key))
        for dep in deps:
            if dep not in children:
                raise ValueError(f"{key}: unknown prerequisite {dep}")
            children[dep].append(key)
    sorted_ids = []
    while heap:
        _, key = heapq.heappop(heap)
        sorted_ids.append(key)
        for child in children[key]:
            degree[child] -= 1
            if not degree[child]:
                heapq.heappush(heap, (items[child]["priority"], child))
    if len(sorted_ids) != len(items):
        unresolved = ", ".join(sorted(k for k, n in degree.items() if n)[:8])
        raise ValueError(f"dependency cycle prevents ordering: {unresolved}")
    return sorted_ids


def plan(baseline, observed):
    fields(baseline, ("set", "props"), "baseline")
    fields(observed, ("set", "observations"), "snapshot")
    set_id = identifier(baseline["set"], "baseline set")
    if set_id != identifier(observed["set"], "snapshot set"):
        raise ValueError("baseline and snapshot refer to different sets")
    expected = indexed(baseline["props"], "props")
    actual = indexed(observed["observations"], "observations")
    items = {}
    observations = {}
    for key, row in expected.items():
        fields(row, ("id", "cm", "tolerance_cm", "priority", "after"), key)
        loc = coords(row["cm"], key)
        tol = number(row["tolerance_cm"], key)
        priority, deps = row["priority"], row["after"]
        if tol < 0 or type(priority) is not int or not 1 <= priority <= 5 or type(deps) is not list:
            raise ValueError(f"{key}: invalid priority, tolerance or prerequisite list")
        deps = [identifier(dep, key) for dep in deps]
        if len(deps) > 50 or len(set(deps)) != len(deps) or key in deps:
            raise ValueError(f"{key}: invalid prerequisites")
        items[key] = {"loc": loc, "tol": tol, "priority": priority, "after": sorted(deps)}
    for key, row in actual.items():
        state = row.get("state")
        if state not in ("located", "absent", "unobserved"):
            raise ValueError(f"{key}: invalid observation state")
        fields(row, ("id", "state", "cm") if state == "located" else ("id", "state"), key)
        observations[key] = (state, coords(row["cm"], key) if state == "located" else None)

    entries = {}
    with localcontext() as ctx:
        ctx.prec = 36
        for key in order_items(items):
            item = items[key]
            state, loc = observations.get(key, ("omitted", None))
            delta = None if loc is None else sum((a - b) ** 2 for a, b in zip(loc, item["loc"]))
            status = {"omitted": "undetermined", "unobserved": "undetermined",
                      "absent": "missing"}.get(state)
            if status is None:
                status = "verified" if delta <= item["tol"] ** 2 else "shifted"
            blocked_by = [dep for dep in item["after"] if
                          entries[dep]["status"] != "verified" or entries[dep]["blocked_by"]]
            entries[key] = {
                "id": key, "status": status, "observation": state, "priority": item["priority"],
                "blocked_by": blocked_by, "expected_cm": [str(a) for a in item["loc"]],
                "observed_cm": [str(a) for a in loc] if loc is not None else None,
                "tolerance_cm": str(item["tol"]),
                "action": {"verified": "none", "undetermined": "inspect",
                           "missing": "restore", "shifted": "reposition"}[status],
            }
    unexpected = [{"id": key, "observation": observations[key][0], "action": "review"}
                  for key in sorted(observations.keys() - items.keys())]
    return {"set": set_id,
            "steps": [entry for entry in entries.values() if entry["status"] != "verified" or entry["blocked_by"]],
            "verified_count": sum(entry["status"] == "verified" and not entry["blocked_by"]
                                  for entry in entries.values()),
            "unexpected": unexpected}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("snapshot")
    args = parser.parse_args(argv)
    try:
        result = plan(read(args.baseline), read(args.snapshot))
    except (OSError, ValueError, InvalidOperation, RecursionError) as err:
        print(f"studio-set-reset: {err}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(bool(result["steps"] or result["unexpected"]))


if __name__ == "__main__":
    sys.exit(main())
