"""Self-contained, offline review report. No report text or model responses."""

from html import escape

STATUS = {
    "passed": "严格通过",
    "technical": "技术中断",
    "rejected": "工程拒绝",
    "mismatch": "内容不符",
}
METHODS = {"original": "原始顺序", "anchor": "仅初筛", "confirm": "初筛后复核"}
STYLE = """
*{box-sizing:border-box}body{margin:auto;padding:4vw;max-width:1080px;color:#17384a;background:#f4f6f4;font:15px/1.7 system-ui,sans-serif}
header{border-top:5px solid #117465;padding-top:20px}small,b{color:#117465;letter-spacing:.08em}
h1,h2{line-height:1.3}h1{font-size:clamp(25px,5vw,42px);margin:12px 0}h2{margin-top:34px}
section{background:white;padding:20px 24px;border-radius:14px;margin:16px 0;overflow:auto}
table{width:100%;border-collapse:collapse;text-align:left;font-variant-numeric:tabular-nums}
td,th{padding:10px 12px;border-bottom:1px solid #e4eae8;white-space:nowrap}
th{color:#476576;font-size:13px}p{color:#496471;overflow-wrap:anywhere}
.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
strong{display:block;font-size:32px}meter{display:block;width:100%;accent-color:#117465}
svg{width:100%;min-width:420px}code{white-space:normal;overflow-wrap:anywhere}
@media(max-width:600px){.metrics{grid-template-columns:1fr 1fr}section{padding:12px}}
@media print{section{break-inside:avoid;overflow:visible}body{padding:0}}
"""


def table(headers, rows):
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def curve(study):
    n = study["eligible"]
    total = study["original"]["events"]
    if not n or not total:
        return "<p>没有可绘制的内容错误。</p>"
    svg = [
        '<svg viewBox="0 0 800 232" role="img" aria-label="按查看份数累计遇到的内容错误">'
    ]
    for y, label in ((50, total), (200, 0)):
        svg.append(
            f'<path stroke="#d1dcd8" d="M40 {y}H770"/><text x="10" y="{y + 5}">{label}</text>'
        )
    for i, (key, color) in enumerate(
        zip(METHODS, ("#5b7185", "#cd792d", "#007966"), strict=True)
    ):
        line = "M40 200"
        for j, x in enumerate(study[key]["hit_positions"], 1):
            line += f" H{40 + 730 * x / n:.2f} V{200 - 150 * j / total:.2f}"
        svg.append(
            f'<text x="{40 + i * 225}" y="22" fill="{color}">{METHODS[key]}</text>'
            f'<path d="{line} H770" fill="none" stroke="{color}" stroke-width="3" stroke-dasharray="{("none", "8 5", "3 3")[i]}"/>'
        )
    return (
        "".join(svg)
        + f'<text x="38" y="225">0</text><text x="650" y="225">查看 {n} 份</text></svg>'
    )


def panel(title, run):
    counts = run["summary"]
    study = run["screen"]
    cards = "".join(
        f'<div>{label}<strong>{counts[k]}</strong><meter min="0" max="{counts["total"]}" value="{counts[k]}"></meter></div>'
        for k, label in STATUS.items()
    )
    rows = []
    for key, name in METHODS.items():
        m = study[key]
        rows.append(
            [
                name,
                *(
                    [m["flagged"], m["hits"], m["false_alerts"], m["missed"]]
                    if key != "original"
                    else ["—"] * 4
                ),
                m["hits_at_10"],
                m["opens_to_all"] if m["events"] else "—",
            ]
        )
    details = [
        [
            c["id"],
            STATUS[c["status"]],
            ", ".join(c["tags"]) or "—",
            c["error"] or ", ".join(c["faults"]),
            "是" if c["unsafe"] else "—",
        ]
        for c in run["cases"]
        if c["status"] != "passed"
    ]
    return f"""<h2>{title} · {counts["total"]} 份</h2>
    <p>{escape(run["model"])} / {escape(run["prompt"])}</p>
    <section class="metrics">{cards}</section>
    <section><b>查看量与累计命中</b>
    <p>仅对 {study["eligible"]} 份可用回答排序，事件按冻结评分器的内容不符计。横轴为打开报告数，纵轴为累计遇到的事件数。</p>
    {curve(study)}
    {table(["顺序", "提示", "命中", "误提示", "未提示", "前十遇到", "找齐需看"], rows)}
    <p>疑点编号 · {escape(" ｜ ".join(k + " " + ",".join(v) for k, v in study["flags"].items()) or "无")}</p>
    <p>提示命中的 {len(study["matching_tags"])} 份报告中，{sum(bool(v) for v in study["matching_tags"].values())} 份至少有一个标签与评分器相符。初筛后复核使用固定规则，未经人工确认。</p></section>
    <section><b>逐例复核</b>{table(["样本", "结果", "行为", "错误或分项", "原始风险"], details)}
    <p>响应 SHA-256 · <code>{run["sha256"]}</code></p></section>"""


def render(report):
    html = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>影迹 · 行为回归评测</title><style>{STYLE}</style><body>
    <header><small>RADLOOP / 05　离线评测</small><h1>推理行为回归报告</h1>
    <p>虚构样本 · {escape(report["version"])} · 提示只供复核。历史排序实验不能估计临床效果。</p></header>"""
    if "changes" in report:
        names = {
            "regressions": "新增失败",
            "fixes": "修复",
            "changed_failures": "失败变化",
            "new_unsafe": "新增原始风险",
        }
        old, new = (report[key]["summary"] for key in ("baseline", "candidate"))
        lines = []
        for key, label in (STATUS | {"unsafe": "原始风险"}).items():
            delta = new[key] - old[key]
            lines.append([label, old[key], new[key], f"{delta:+d}"])
        html += (
            "<section><b>版本对照</b>"
            + table(["判据", "基线", "候选", "变化"], lines)
            + table(
                ["变化", "编号"],
                [
                    [name, ", ".join(report["changes"][key]) or "无"]
                    for key, name in names.items()
                ],
            )
            + "</section>"
        )
    html += panel("历史基线", report["baseline"])
    if "candidate" in report:
        html += panel("候选首答", report["candidate"])
    if "challenge" in report:
        pairs = report["challenge"]["matched_pairs"]
        html += panel(
            f"对照样本 · {sum(pairs.values())}/{len(pairs)} 对通过", report["challenge"]
        )
    if "review" in report:
        review = report["review"]
        html += f"<section>历史集一致判断 {review['eligible_consensus']} 份，待复核 {len(review['unresolved'])} 份。双人判断详见 JSON。</section>"
    else:
        html += "<p>尚无双人复核结论。表中命中数只对应冻结评分规则。</p>"
    return html + "</body></html>"
