#!/usr/bin/env python3
"""Livestream review agent.

Reads one livestream session's records from a CSV file, computes the
key review metrics (GMV, conversion rate, hourly output, ad ROI, ...),
and writes a Markdown review report with rule-generated conclusions
and next actions.

Optionally, with --llm and an OPENAI_API_KEY set, it calls a
chat-completions API once to add a natural-language review paragraph.

Standard library only. No third-party dependencies.
"""

import argparse
import csv
import io
import json
import os
import sys
import urllib.request
from dataclasses import dataclass


@dataclass
class Session:
    date: str
    start_time: str
    duration_hours: float
    gmv: float
    viewers: int
    orders: int
    ad_spend: float


REQUIRED_COLUMNS = [
    "date",
    "start_time",
    "duration_hours",
    "gmv",
    "viewers",
    "orders",
    "ad_spend",
]


def read_sessions(path):
    """Read sessions from a CSV file.

    Lines starting with '#' are treated as comments and skipped.
    Returns a list of Session objects.
    """
    with open(path, encoding="utf-8", newline="") as f:
        raw_lines = [line for line in f if not line.lstrip().startswith("#")]
    if not raw_lines:
        raise ValueError("no data rows found in %s" % path)
    reader = csv.DictReader(io.StringIO("".join(raw_lines)))
    missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError("missing columns: %s" % ", ".join(missing))
    sessions = []
    for row in reader:
        try:
            sessions.append(
                Session(
                    date=row["date"].strip(),
                    start_time=row["start_time"].strip(),
                    duration_hours=float(row["duration_hours"]),
                    gmv=float(row["gmv"]),
                    viewers=int(row["viewers"]),
                    orders=int(row["orders"]),
                    ad_spend=float(row["ad_spend"]),
                )
            )
        except (KeyError, ValueError, AttributeError) as exc:
            raise ValueError("bad row %r: %s" % (row, exc)) from exc
    if not sessions:
        raise ValueError("no data rows found in %s" % path)
    return sessions


def conversion_of(session):
    """Conversion rate (orders / viewers) of one session."""
    if session.viewers <= 0:
        return 0.0
    return session.orders / session.viewers


def compute_metrics(sessions):
    """Compute review metrics for a list of sessions."""
    if not sessions:
        raise ValueError("no sessions to review")
    total_gmv = sum(s.gmv for s in sessions)
    total_viewers = sum(s.viewers for s in sessions)
    total_orders = sum(s.orders for s in sessions)
    total_hours = sum(s.duration_hours for s in sessions)
    total_spend = sum(s.ad_spend for s in sessions)
    best = max(sessions, key=lambda s: s.gmv)
    worst = min(sessions, key=lambda s: s.gmv)
    best_conv = max(sessions, key=conversion_of)
    worst_conv = min(sessions, key=conversion_of)
    by_day = {}
    for s in sessions:
        by_day[s.date] = by_day.get(s.date, 0.0) + s.gmv
    peak_day, peak_day_gmv = max(by_day.items(), key=lambda kv: kv[1])
    dates = sorted(s.date for s in sessions)
    roi = (total_gmv / total_spend) if total_spend > 0 else None
    return {
        "count": len(sessions),
        "first_date": dates[0],
        "last_date": dates[-1],
        "total_gmv": total_gmv,
        "avg_gmv": total_gmv / len(sessions),
        "total_viewers": total_viewers,
        "total_orders": total_orders,
        "conversion": (total_orders / total_viewers) if total_viewers else 0.0,
        "total_hours": total_hours,
        "avg_duration": total_hours / len(sessions),
        "gmv_per_hour": (total_gmv / total_hours) if total_hours else 0.0,
        "best": best,
        "worst": worst,
        "best_conversion": best_conv,
        "worst_conversion": worst_conv,
        "peak_day": peak_day,
        "peak_day_gmv": peak_day_gmv,
        "total_ad_spend": total_spend,
        "sessions_with_spend": sum(1 for s in sessions if s.ad_spend > 0),
        # Gross ratio: total GMV (including organic sales) per ad yuan.
        # Only meaningful when there was ad spend; see the report note.
        "roi": roi,
    }


def build_findings(metrics):
    """Rule-generated conclusions, as a list of Markdown bullet lines."""
    m = metrics
    lines = []
    lines.append(
        "- 共复盘 %d 场，总成交额 %s 元，场均 %s 元。"
        % (m["count"], fmt_money(m["total_gmv"]), fmt_money(m["avg_gmv"]))
    )
    conv = m["conversion"]
    if conv >= 0.025:
        conv_note = "转化率健康。"
    elif conv >= 0.015:
        conv_note = "转化率中等，有提升空间。"
    else:
        conv_note = "转化率偏低，是最优先的改进点。"
    lines.append(
        "- 整体转化率 %s（订单 %s / 观看 %s 人次）。%s"
        % (
            fmt_pct(conv),
            fmt_int(m["total_orders"]),
            fmt_int(m["total_viewers"]),
            conv_note,
        )
    )
    lines.append(
        "- 小时产出 %s 元/小时（总时长 %s 小时）。"
        % (fmt_money(m["gmv_per_hour"]), fmt_num(m["total_hours"]))
    )
    lines.append(
        "- 最好的一场是 %s %s，成交额 %s 元，占总成交额 %s。"
        % (
            m["best"].date,
            m["best"].start_time,
            fmt_money(m["best"].gmv),
            fmt_pct(m["best"].gmv / m["total_gmv"]),
        )
    )
    lines.append(
        "- 最差的一场是 %s %s，成交额 %s 元，仅为场均的 %s。"
        % (
            m["worst"].date,
            m["worst"].start_time,
            fmt_money(m["worst"].gmv),
            fmt_pct(m["worst"].gmv / m["avg_gmv"]),
        )
    )
    lines.append(
        "- 峰值日是 %s，当日成交额 %s 元。"
        % (m["peak_day"], fmt_money(m["peak_day_gmv"]))
    )
    lines.append(
        "- 转化率最高的一场是 %s（%s），最低的一场是 %s（%s）。"
        % (
            m["best_conversion"].date,
            fmt_pct(conversion_of(m["best_conversion"])),
            m["worst_conversion"].date,
            fmt_pct(conversion_of(m["worst_conversion"])),
        )
    )
    if m["roi"] is not None:
        if m["roi"] >= 10:
            roi_note = "投放杠杆较高。"
        elif m["roi"] >= 5:
            roi_note = "投放杠杆一般。"
        else:
            roi_note = "投放杠杆偏低，需要检查投放效率。"
        lines.append(
            "- 投放总花费 %s 元（%d 场有投放），整体投放 ROI 为 %s（每 1 元投放对应 %s 元成交额，粗口径，含自然流量）。%s"
            % (
                fmt_money(m["total_ad_spend"]),
                m["sessions_with_spend"],
                fmt_num(m["roi"]),
                fmt_num(m["roi"]),
                roi_note,
            )
        )
    else:
        lines.append("- 本期没有投放花费，未计算投放 ROI。")
    return lines


def build_next_actions(metrics):
    """Rule-generated next actions, as a list of numbered Markdown lines."""
    m = metrics
    actions = []
    actions.append(
        "复盘最好场次（%s）的选品、价格带与话术，把可复制的点写进开播 SOP。"
        % m["best"].date
    )
    if m["worst"].gmv < 0.6 * m["avg_gmv"]:
        actions.append(
            "重点复盘最差场次（%s）：检查当天选品、开播时段、主播状态与库存。"
            % m["worst"].date
        )
    if m["conversion"] < 0.02:
        actions.append(
            "转化率偏低，优先优化商品讲解节奏、价格锚点与下单引导，再看下期转化率是否回升。"
        )
    if m["roi"] is not None and m["roi"] < 5:
        actions.append(
            "投放 ROI 偏低，收紧投放人群定向，先小预算测试素材再放量。"
        )
    if m["roi"] is not None and m["roi"] >= 10:
        actions.append(
            "投放杠杆较高，可在 ROI 稳定的场次适度追加预算，同时盯住转化率不要被放量冲淡。"
        )
    if m["sessions_with_spend"] and m["sessions_with_spend"] < m["count"]:
        actions.append(
            "有 %d 场未投放，对比投放场与自然流场的场均成交额与转化率，判断投放的增量价值。"
            % (m["count"] - m["sessions_with_spend"])
        )
    actions.append("把本期结论沉淀为一页复盘，下期开播前对照检查。")
    return actions


def fmt_money(value):
    return "%s" % format(value, ",.2f")


def fmt_int(value):
    return "%s" % format(value, ",")


def fmt_num(value):
    return "%s" % format(value, ",.2f")


def fmt_pct(value):
    return "%.2f%%" % (value * 100)


def generate_report(metrics, llm_text=None, llm_status="not requested", note=""):
    """Render the Markdown review report."""
    m = metrics
    out = []
    out.append("# 直播复盘报告")
    out.append("")
    out.append(
        "复盘周期：%s 至 %s（共 %d 场）"
        % (m["first_date"], m["last_date"], m["count"])
    )
    out.append("")
    out.append("## 核心指标")
    out.append("")
    out.append("| 指标 | 数值 |")
    out.append("| --- | --- |")
    out.append("| 场次 | %d |" % m["count"])
    out.append("| 总成交额 | %s 元 |" % fmt_money(m["total_gmv"]))
    out.append("| 场均成交额 | %s 元 |" % fmt_money(m["avg_gmv"]))
    out.append("| 总观看 | %s 人次 |" % fmt_int(m["total_viewers"]))
    out.append("| 总订单 | %s 单 |" % fmt_int(m["total_orders"]))
    out.append("| 整体转化率 | %s |" % fmt_pct(m["conversion"]))
    out.append("| 总时长 | %s 小时 |" % fmt_num(m["total_hours"]))
    out.append("| 小时产出 | %s 元/小时 |" % fmt_money(m["gmv_per_hour"]))
    if m["roi"] is not None:
        out.append("| 投放总花费 | %s 元 |" % fmt_money(m["total_ad_spend"]))
        out.append("| 投放 ROI（粗口径） | %s |" % fmt_num(m["roi"]))
    out.append("")
    out.append("## 关键结论")
    out.append("")
    out.extend(build_findings(m))
    out.append("")
    out.append("## 下一步动作")
    out.append("")
    for i, action in enumerate(build_next_actions(m), start=1):
        out.append("%d. %s" % (i, action))
    out.append("")
    if llm_text:
        out.append("## AI 复盘（LLM 生成）")
        out.append("")
        out.append(llm_text)
        out.append("")
    elif llm_status == "skipped (未配置 OPENAI_API_KEY)":
        out.append("未启用 LLM 叙述：未配置 OPENAI_API_KEY，已跳过。")
        out.append("")
    elif llm_status == "failed":
        out.append("LLM 叙述调用失败，已跳过，指标与规则结论不受影响。")
        out.append("")
    else:
        out.append(
            "未启用 LLM 叙述。如需 AI 自然语言复盘，设置 OPENAI_API_KEY 后使用 --llm 运行。"
        )
        out.append("")
    if note:
        out.append("## 数据说明")
        out.append("")
        out.append(note)
        out.append("")
    if m["roi"] is not None:
        out.append(
            "注：投放 ROI 为粗口径（分子为全部成交额，含自然流量），仅用于趋势对比；真实归因 ROI 以投放后台数据为准。"
        )
        out.append("")
    return "\n".join(out)


def build_llm_prompt(metrics):
    """Build the prompt for the optional LLM narrative."""
    m = metrics
    lines = [
        "你是一位直播运营复盘助手。请根据以下直播复盘指标，用中文写一段 150 字左右的自然语言复盘："
        "肯定做得好的地方，指出最值得改进的一点，并给出一个具体的下一步动作。不要编造指标之外的数字。",
        "",
        "场次：%d 场" % m["count"],
        "总成交额：%s 元，场均 %s 元"
        % (fmt_money(m["total_gmv"]), fmt_money(m["avg_gmv"])),
        "总观看：%s 人次，总订单：%s 单，整体转化率：%s"
        % (
            fmt_int(m["total_viewers"]),
            fmt_int(m["total_orders"]),
            fmt_pct(m["conversion"]),
        ),
        "小时产出：%s 元/小时" % fmt_money(m["gmv_per_hour"]),
        "最好场次：%s，成交额 %s 元" % (m["best"].date, fmt_money(m["best"].gmv)),
        "最差场次：%s，成交额 %s 元"
        % (m["worst"].date, fmt_money(m["worst"].gmv)),
        "峰值日：%s，当日成交额 %s 元"
        % (m["peak_day"], fmt_money(m["peak_day_gmv"])),
    ]
    if m["roi"] is not None:
        lines.append(
            "投放总花费：%s 元，整体 ROI：%s"
            % (fmt_money(m["total_ad_spend"]), fmt_num(m["roi"]))
        )
    return "\n".join(lines)


def call_llm(prompt, model=None, timeout=30):
    """Call a chat-completions API once. Returns the text, or None.

    Requires OPENAI_API_KEY. OPENAI_BASE_URL defaults to
    https://api.openai.com/v1; OPENAI_MODEL defaults to gpt-4o-mini.
    Returns None when no API key is configured.
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return None
    base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip(
        "/"
    )
    model = model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "你是一位直播运营复盘助手。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.7,
    }
    req = urllib.request.Request(
        base_url + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + api_key,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"].strip()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="直播数据复盘 Agent：读场次 CSV，算指标，生成 Markdown 复盘报告。"
    )
    parser.add_argument(
        "--input",
        default="data/sample_sessions.csv",
        help="场次 CSV 文件（默认：data/sample_sessions.csv）",
    )
    parser.add_argument(
        "--output",
        default="report.md",
        help="输出的 Markdown 报告（默认：report.md）",
    )
    parser.add_argument(
        "--llm",
        action="store_true",
        help="调用 LLM 生成一段自然语言复盘（需设置 OPENAI_API_KEY）",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="LLM 模型名（默认取 OPENAI_MODEL 或 gpt-4o-mini）",
    )
    parser.add_argument(
        "--note",
        default="",
        help="写进报告数据说明里的一句话（如：示例数据说明）",
    )
    args = parser.parse_args(argv)

    sessions = read_sessions(args.input)
    metrics = compute_metrics(sessions)

    llm_text = None
    llm_status = "not requested"
    if args.llm:
        if not os.environ.get("OPENAI_API_KEY"):
            llm_status = "skipped (未配置 OPENAI_API_KEY)"
        else:
            try:
                llm_text = call_llm(build_llm_prompt(metrics), model=args.model)
                llm_status = (
                    "generated" if llm_text else "skipped (LLM 返回为空）"
                )
            except Exception as exc:  # noqa: BLE001 - report and continue
                print("LLM 调用失败，已跳过：%s" % exc, file=sys.stderr)
                llm_status = "failed"

    report = generate_report(
        metrics, llm_text=llm_text, llm_status=llm_status, note=args.note
    )
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(report)
    print(report)
    print("报告已写入 %s" % args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
