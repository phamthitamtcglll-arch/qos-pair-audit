"""Offline offered/requested QoS audit of one ROS 2 topic info -v capture."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

POLICIES = {
    "Reliability": ("BEST_EFFORT", "RELIABLE"),
    "Durability": ("VOLATILE", "TRANSIENT_LOCAL"),
    "Liveliness": ("AUTOMATIC", "MANUAL_BY_TOPIC"),
}
DURATIONS = ("Deadline", "Liveliness lease duration")
ROLES = {"PUBLISHER": "Publisher count", "SUBSCRIPTION": "Subscription count"}


def parse(text):
    """Discard GIDs and unrelated fields. Reject incomplete or concatenated captures."""
    counts, endpoints, current = {}, [], None
    for line in text.splitlines():
        key, sep, value = line.strip().partition(":")
        if not sep:
            continue
        value = value.strip()
        if key in ROLES.values():
            if key in counts or not re.fullmatch(r"[0-9]+", value):
                raise ValueError("expected a single snapshot with numeric endpoint counts")
            counts[key] = int(value)
            current = None
        elif key == "Node name":
            current = {"Node name": value}
            endpoints.append(current)
        elif key in {"Node namespace", "Topic type", "Topic type hash", "Endpoint type",
                     *POLICIES, *DURATIONS}:
            if current is None or key in current:
                raise ValueError("malformed endpoint block")
            current[key] = value
    groups = {role: [] for role in ROLES}
    for endpoint in endpoints:
        role = endpoint.get("Endpoint type")
        if role not in groups or not endpoint.get("Topic type") or not endpoint["Node name"]:
            raise ValueError("missing endpoint role, type or node")
        groups[role].append(endpoint)
    for role, label in ROLES.items():
        if counts.get(label) != len(groups[role]):
            raise ValueError(f"{label} missing or inconsistent. Recapture with -v.")
    return groups["PUBLISHER"], groups["SUBSCRIPTION"]


def duration(raw):
    if raw == "Infinite":
        return math.inf
    match = re.fullmatch(r"([0-9]+) nanoseconds", raw or "")
    if match and int(match[1]) > 0:
        return int(match[1])
    return None


def compare(pub, sub):
    failures, unknown, notes = [], [], []
    if pub["Topic type"] != sub["Topic type"]:
        failures.append("Topic type")
    else:
        hashes = [e.get("Topic type hash", "") for e in (pub, sub)]
        if all(h.startswith("RIHS01_") for h in hashes) and hashes[0] != hashes[1]:
            unknown.append("Different type hashes")
    for field, order in POLICIES.items():
        a, b = pub.get(field), sub.get(field)
        if a not in order or b not in order:
            unknown.append(field)
        elif order.index(a) < order.index(b):
            failures.append(field)
    for field in DURATIONS:
        a, b = duration(pub.get(field)), duration(sub.get(field))
        if a is None or b is None:
            unknown.append(field)
        elif a > b:
            failures.append(field)
    if pub.get("Durability") == "TRANSIENT_LOCAL" and sub.get("Durability") == "VOLATILE":
        notes.append("Live data only. A late subscriber can miss retained samples.")
    status = "incompatible" if failures else "unknown" if unknown else "compatible"
    return dict(status=status, blocking=failures, unresolved=unknown, notes=notes)


def audit(text, overrides=None, show_names=False):
    pubs, subs = parse(text)
    if not pubs or not subs:
        raise ValueError("both publishers and subscriptions are required for comparison")
    if len(pubs)*len(subs) > 100000:
        raise ValueError("too many pairs")
    overrides = overrides or {}
    def describe(endpoint, label):
        info = {"id": label, "policies": {f: endpoint.get(f) for f in (*POLICIES, *DURATIONS)}}
        if show_names:
            info["node"] = endpoint.get("Node namespace", "/").rstrip("/") + "/" + endpoint["Node name"]
        return info

    pairs, endpoints = [], []
    for i, pub in enumerate(pubs, 1):
        endpoints.append(describe(pub, f"P{i}"))
    for j, sub in enumerate(subs, 1):
        endpoints.append(describe(sub, f"S{j}"))
        for i, pub in enumerate(pubs, 1):
            row = dict(publisher=f"P{i}", subscriber=f"S{j}", **compare(pub, sub))
            if overrides:
                row["scenario"] = compare(pub, {**sub, **overrides})
            pairs.append(row)
    return dict(endpoints=endpoints, pairs=pairs,
                counts=dict(Counter(p["status"] for p in pairs)), overrides=overrides)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("capture", help="UTF-8 file or - for stdin")
    p.add_argument("--json", action="store_true")
    p.add_argument("--names", action="store_true", help="include node names in local reports")
    for name in ("Reliability", "Durability"):
        p.add_argument("--try-" + name.lower(), choices=POLICIES[name],
                       help="preview a different request on every subscriber")
    args = p.parse_args(argv)
    overrides = {k: v for k, v in (("Reliability", args.try_reliability),
                                   ("Durability", args.try_durability)) if v}
    try:
        text = sys.stdin.read() if args.capture == "-" else Path(args.capture).read_text(encoding="utf-8-sig")
        result = audit(text, overrides, args.names)
    except (ValueError, OSError) as exc:
        print("Input error:", ascii(str(exc)), file=sys.stderr)
        return 2
    counts = result["counts"]
    code = 1 if counts.get("incompatible") else 3 if counts.get("unknown") else 0
    result["exit_code"] = code
    if args.json:
        print(json.dumps(result))
    else:
        for e in result["endpoints"]:
            if args.names:
                print(e["id"], ascii(e["node"]))
        for pair in result["pairs"]:
            print(pair["publisher"], "->", pair["subscriber"], pair["status"],
                  ", ".join(pair["blocking"] + pair["unresolved"]))
            for note in pair["notes"]:
                print("  " + note)
            if overrides:
                print("  preview:", pair["scenario"]["status"], *pair["scenario"]["notes"])
    return code


if __name__ == "__main__":
    raise SystemExit(main())
