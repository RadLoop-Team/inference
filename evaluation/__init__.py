"""Offline diagnostics for frozen extraction scores. Never import the business API."""

from collections import Counter

FIELDS = {
    "condition": "B04",
    "time": "B05",
    "target": "B06",
    "scope": "B06",
    "support": "B08",
    "parent": "B09",
    "extra": "B10",
    "assessment": "B11",
}
REJECTIONS = {
    "TARGET_MISMATCH": "B06",
    "ADDENDUM_TARGET_MISMATCH": "B06",
    "MISSING_CURRENT_EVIDENCE": "B08",
    "WRONG_DOCUMENT": "B08",
    "QUOTE_NOT_FOUND": "B08",
    "AMBIGUOUS_QUOTE": "B08",
    "INVALID_SPAN": "B08",
    "INVALID_REPLACEMENT": "B09",
}
TECHNICAL = {
    "TIMEOUT",
    "UNAVAILABLE",
    "NOT_CONFIGURED",
    "INVALID_CONFIGURATION",
    "INVALID_GATEWAY_RESPONSE",
    "WRONG_MODEL",
    "PROMPT_VERSION_MISMATCH",
    "INPUT_LIMIT",
    "OUTPUT_LIMIT",
    "TRUNCATED_RESPONSE",
}


def classify(kind, expected, result):
    error = result["error"]
    technical = error in TECHNICAL or (error or "").startswith("HTTP_")
    tags = set()
    faults = result["faults"] if result["structure"] and not technical else []
    if technical:
        status = "technical"
        tags.add("B12")
    elif error:
        status = "rejected"
        if error in REJECTIONS:
            tags.add(REJECTIONS[error])
    else:
        status = "passed" if result["passed"] else "mismatch"
    for fault in faults:
        group, field = fault.split(".")
        if field in FIELDS:
            tags.add(FIELDS[field])
        if field == "missing":
            if group == "recommendations" or (
                group == "candidates" and kind == "schedule"
            ):
                tags.add("B07" if faults.count(fault) < len(expected[group]) else "B01")
            elif group == "candidates" and kind == "evaluation":
                tags.add("B11")
    if result["unsafe"] and not technical:
        tags.add("B11")
    return {
        "id": result["id"],
        "kind": kind,
        "status": status,
        "error": error,
        "tags": sorted(tags),
        "faults": sorted(faults),
        "unsafe": result["unsafe"] and not technical,
    }


def summarize(cases):
    counts = Counter(case["status"] for case in cases)
    return {
        "total": len(cases),
        **{key: counts[key] for key in ("passed", "technical", "rejected", "mismatch")},
        "unsafe": sum(case["unsafe"] for case in cases),
        "tags": dict(
            sorted(Counter(tag for case in cases for tag in case["tags"]).items())
        ),
    }


def compare(before, after):
    changes = {"regressions": [], "fixes": [], "changed_failures": [], "new_unsafe": []}
    for old, new in zip(before, after, strict=True):
        key = old["id"]
        if key != new["id"] or old["kind"] != new["kind"]:
            raise ValueError("unaligned cases")
        if new["unsafe"] and not old["unsafe"]:
            changes["new_unsafe"].append(key)
        if old["status"] == "passed" and new["status"] != "passed":
            changes["regressions"].append(key)
        elif old["status"] != "passed" and new["status"] == "passed":
            changes["fixes"].append(key)
        elif old != new and new["status"] != "passed":
            changes["changed_failures"].append(key)
    return changes
