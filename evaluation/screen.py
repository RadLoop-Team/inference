"""Blind, deterministic triage. Never use reference answers to rank cases."""

import json
import re

from . import TECHNICAL


def screen(data, row):
    error = row.get("error")
    if error in TECHNICAL or (error or "").startswith("HTTP_"):
        return "technical", []
    if error:
        return "rejected", []
    try:
        reply = json.loads(row["raw"])
    except ValueError:
        return "rejected", []
    if not isinstance(reply, dict) or not isinstance(reply.get("candidates"), list):
        return "rejected", []
    facts = reply["candidates"]
    if not all(isinstance(f, dict) for f in facts):
        return "rejected", []
    text = data["documents"][-1]["text"]
    kind = data["kind"]
    flags = []
    if kind == "schedule":
        if not re.search("复查|随访|复诊|复检", text):
            return "other", []
        # Count actionable clauses, not every occurrence of a follow-up word.
        clauses = [
            s
            for s in re.split("[。；！]", text)
            if re.search("复查|随访|复诊|复检", s)
            and re.search("建议|请于|安排|要求", s)
            and not re.search("无需|不建议|取消|已执行|已完成|暂不", s)
        ]
        proposals = [f for f in facts if f.get("action") in ("recommend", "replace")]
        if len(clauses) > len(proposals):
            flags.append("B07" if proposals else "B01")
        if any(f.get("qualifiers") for f in proposals) and not re.search(
            "若|如|仅|前提|条件", text
        ):
            flags.append("B04")
        for sentence in re.split("[。；！]", text):
            for fact in proposals:
                target = fact.get("target")
                if not isinstance(target, str) or not target or target not in sentence:
                    continue
                if re.search("已执行|已完成|既往", sentence):
                    flags.append("B02")
                if re.search("无需|不建议|暂不", sentence):
                    flags.append("B03")
    elif kind == "evaluation":
        if facts:
            return "other", []
        if re.search("较|对照|相比|变化|增大|减小", text):
            flags.append("B11")
    else:
        if not re.search("撤|更正|修正|作废", text):
            return "other", []
        if not reply.get("withdrawals") and re.search("撤|作废", text):
            flags.append("B09")
    return "anchor", sorted(set(flags))


def metrics(order, events, flagged):
    """Unique reports, stable source order within each tier."""
    ranked = [key for key in order if key in flagged] + [
        key for key in order if key not in flagged
    ]
    hits = events & flagged
    return {
        "events": len(events),
        "flagged": len(flagged),
        "hits": len(hits),
        "false_alerts": len(flagged - events),
        "missed": len(events - flagged),
        "hits_at_10": len(events.intersection(ranked[:10])),
        "opens_to_all": max(
            (n for n, key in enumerate(ranked, 1) if key in events), default=0
        ),
        "hit_positions": [n for n, key in enumerate(ranked, 1) if key in events],
    }


def study(cases, decisions):
    eligible = [c for c in cases if c["status"] in ("passed", "mismatch")]
    order = [c["id"] for c in eligible]
    events = {c["id"] for c in eligible if c["status"] == "mismatch"}
    anchors = {key for key in order if decisions[key][0] == "anchor"}
    flags = {key: decisions[key][1] for key in order if decisions[key][1]}
    return {
        "eligible": len(order),
        "flags": flags,
        "matching_tags": {
            case["id"]: sorted(set(case["tags"]) & set(flags[case["id"]]))
            for case in eligible
            if case["id"] in events and case["id"] in flags
        },
        "original": metrics(order, events, set()),
        "anchor": metrics(order, events, anchors),
        "confirm": metrics(order, events, set(flags)),
    }
