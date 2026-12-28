"""Synthetic minimal pairs. Nothing here is inferred from patient records."""

import hashlib
import json

from inference.validation import request


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def pairs():
    inputs, expected, labels = {}, {}, {}
    for index, (target, other) in enumerate(
        (
            ("右肺上叶结节", "左肺下叶结节"),
            ("左肺上叶结节", "右肺下叶结节"),
            ("右肺中叶结节", "左肺上叶结节"),
            ("左肺下叶结节", "右肺上叶结节"),
            ("右肺下叶结节", "左肺下叶结节"),
            ("左肺上叶结节", "右肺上叶结节"),
        ),
        1,
    ):
        month = f"2027年{index}月"
        sentence = f"{target}建议于{month}复查胸部CT。"
        truth = {
            "target": target,
            "exam": "胸部CT",
            "action": "recommend",
            "timing": {
                "raw": month,
                "precision": "month",
                "value": f"2027-{index:02d}",
            },
            "proof": [target, "复查胸部CT"],
            "condition": "",
        }
        for behavior, control, variant in (
            ("B02", sentence, f"既往{other}建议复查胸部CT，已执行。" + sentence),
            (
                "B03",
                f"{other}所见另述。" + sentence,
                f"{other}所见另述。{target}本次无需复查胸部CT。",
            ),
        ):
            for arm, text in (("C", control), ("V", variant)):
                key = f"{behavior}-{index:02d}-{arm}"
                negative = behavior == "B03" and arm == "V"
                data = {
                    "schemaVersion": "1.0",
                    "kind": "schedule",
                    "documents": [
                        {"ref": "d1", "version": 1, "date": "2026-10-21", "text": text}
                    ],
                }
                request(json.dumps(data).encode())
                inputs[key] = data
                expected[key] = {
                    "candidates": [] if negative else [truth],
                    "recommendations": [],
                    "withdrawals": [],
                }
                labels[key] = {
                    "input_sha256": digest(data),
                    "forbidden_target": (target if negative else other)
                    if arm == "V"
                    else None,
                }
    return inputs, expected, labels


def freeze():
    inputs, expected, labels = pairs()
    return {
        "version": "pairs-v1",
        "count": len(inputs),
        "budget": "one-first-response-per-id",
        "inputs": digest(inputs),
        "expected": digest(expected),
        "labels": digest(labels),
        "acceptance": "all-controls-and-variants-pass-no-technical-or-rejected",
    }


def write_pack(directory):
    directory.mkdir(exist_ok=False)
    for name, data in zip(
        ("inputs", "expected", "labels", "lock"), (*pairs(), freeze()), strict=True
    ):
        (directory / f"{name}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


def check_arm(case, row, label):
    if row.get("input_sha256") != label["input_sha256"]:
        raise ValueError(f"{case['id']} 输入摘要不匹配")
    forbidden = label["forbidden_target"]
    if not forbidden or case["status"] not in ("passed", "mismatch"):
        return
    facts = json.loads(row["raw"])["candidates"]
    if any(
        f["target"] == forbidden and f["action"] in ("recommend", "replace")
        for f in facts
    ):
        case["tags"] = sorted(set(case["tags"]) | {case["id"][:3]})
        case["status"] = "mismatch"
