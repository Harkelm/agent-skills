#!/usr/bin/env python3
"""Render compact structured JSON into T3-native responsive HTML cards."""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any

TONE_VAR = {
    "good": "var(--success, #22c55e)",
    "warn": "var(--warning, #f59e0b)",
    "bad": "var(--destructive, #ef4444)",
    "info": "var(--info, #38bdf8)",
    "accent": "var(--accent, #f59e0b)",
    "neutral": "var(--muted-foreground, #a1a1aa)",
    "chart-1": "var(--chart-1, #f59e0b)",
    "chart-2": "var(--chart-2, #38bdf8)",
    "chart-3": "var(--chart-3, #22c55e)",
    "chart-4": "var(--chart-4, #a78bfa)",
    "chart-5": "var(--chart-5, #fb7185)",
    "chart-6": "var(--chart-6, #2dd4bf)",
}

CSS = """
:root {
  color-scheme: dark light;
}
* { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  background: transparent;
  color: var(--foreground, #e4e4e7);
  font-family: var(--font-sans, system-ui, -apple-system, sans-serif);
  font-size: 13px;
  line-height: 1.45;
  overflow-x: hidden;
}
.vc-stack {
  display: flex;
  flex-direction: column;
  gap: 12px;
  width: 100%;
}
.vc-card {
  background: var(--card, rgba(24, 24, 27, 0.72));
  color: var(--card-foreground, var(--foreground, #e4e4e7));
  border: 1px solid var(--border, rgba(255, 255, 255, 0.12));
  border-radius: var(--radius, 8px);
  padding: 16px;
}
.vc-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}
.vc-title {
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--muted-foreground, #a1a1aa);
}
.vc-sub {
  font-size: 11px;
  color: var(--muted-foreground, #a1a1aa);
}
.vc-kpis {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(135px, 1fr));
  gap: 10px;
}
.vc-kpi {
  background: var(--card, rgba(24, 24, 27, 0.72));
  border: 1px solid var(--border, rgba(255, 255, 255, 0.12));
  border-radius: var(--radius, 8px);
  padding: 12px 14px;
  min-width: 0;
}
.vc-kpi-label {
  font-size: 11px;
  color: var(--muted-foreground, #a1a1aa);
  margin-bottom: 4px;
}
.vc-kpi-val {
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 20px;
  font-weight: 700;
  line-height: 1.15;
  overflow-wrap: anywhere;
}
.vc-kpi-delta {
  margin-top: 4px;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 11px;
  font-weight: 600;
}
.vc-rows {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.vc-row-top {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 5px;
  flex-wrap: wrap;
}
.vc-row-label {
  font-weight: 500;
  min-width: 0;
}
.vc-row-nums {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 12px;
  white-space: nowrap;
}
.vc-muted {
  color: var(--muted-foreground, #a1a1aa);
}
.vc-badge {
  display: inline-block;
  padding: 1px 6px;
  border-radius: 999px;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 11px;
  font-weight: 600;
  border: 1px solid currentColor;
}
.vc-track {
  position: relative;
  height: 10px;
  width: 100%;
  border-radius: 4px;
  background: var(--secondary, rgba(255, 255, 255, 0.08));
  overflow: hidden;
}
.vc-fill {
  height: 10px;
  border-radius: 4px;
}
.vc-pair {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.vc-pair-line {
  display: grid;
  grid-template-columns: 44px 1fr;
  align-items: center;
  gap: 8px;
}
.vc-pair-tag {
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 10px;
  color: var(--muted-foreground, #a1a1aa);
  text-transform: uppercase;
}
.vc-table-wrap {
  width: 100%;
  overflow-x: auto;
}
table.vc-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.vc-table th {
  text-align: left;
  font-size: 11px;
  font-weight: 600;
  color: var(--muted-foreground, #a1a1aa);
  border-bottom: 1px solid var(--border, rgba(255, 255, 255, 0.14));
  padding: 6px 8px 6px 0;
  white-space: nowrap;
}
.vc-table td {
  border-bottom: 1px solid var(--border, rgba(255, 255, 255, 0.07));
  padding: 7px 8px 7px 0;
  vertical-align: top;
}
.vc-table tr:last-child td { border-bottom: none; }
.vc-mono { font-family: var(--font-mono, ui-monospace, monospace); }
.vc-pill {
  display: inline-block;
  padding: 1px 6px;
  border-radius: 4px;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 10px;
  font-weight: 600;
  text-transform: uppercase;
  border: 1px solid currentColor;
}
.vc-row-btn {
  cursor: pointer;
}
.vc-row-btn:hover td {
  background: var(--secondary, rgba(255, 255, 255, 0.04));
}
.vc-detail-row { display: none; }
.vc-detail-row.open { display: table-row; }
.vc-detail-cell {
  font-size: 12px;
  color: var(--muted-foreground, #a1a1aa);
  padding: 6px 8px 10px 8px !important;
  background: var(--code-background, rgba(0, 0, 0, 0.18));
}
.vc-flow {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(112px, 1fr));
  gap: 8px;
}
.vc-node {
  min-width: 0;
  border: 1px solid var(--border, rgba(255, 255, 255, 0.14));
  border-radius: var(--radius, 8px);
  padding: 10px 10px;
  background: var(--secondary, rgba(255, 255, 255, 0.04));
  cursor: pointer;
  text-align: left;
  color: inherit;
  font: inherit;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.vc-node.active {
  border-color: var(--accent, #f59e0b);
  outline: 1px solid var(--accent, #f59e0b);
}
.vc-node-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 4px;
}
.vc-node-role {
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 10px;
  color: var(--muted-foreground, #a1a1aa);
  text-transform: uppercase;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.vc-node-idx {
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 10px;
  color: var(--muted-foreground, #a1a1aa);
}
.vc-node-title {
  font-weight: 600;
  font-size: 12px;
  line-height: 1.25;
}
.vc-node-badge {
  margin-top: 2px;
}
.vc-drawer {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: var(--radius, 6px);
  background: var(--code-background, rgba(0, 0, 0, 0.18));
  border: 1px solid var(--border, rgba(255, 255, 255, 0.1));
  font-size: 12px;
}
.vc-images {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
}
.vc-img-box {
  border: 1px solid var(--border, rgba(255, 255, 255, 0.12));
  border-radius: var(--radius, 8px);
  padding: 8px;
  background: var(--secondary, rgba(255, 255, 255, 0.03));
}
.vc-img-box img {
  display: block;
  width: 100%;
  height: auto;
  border-radius: 4px;
}
.vc-img-cap {
  margin-top: 6px;
  font-size: 11px;
  color: var(--muted-foreground, #a1a1aa);
}
.vc-note {
  margin-top: 8px;
  font-size: 11px;
  color: var(--muted-foreground, #a1a1aa);
}
@media (max-width: 480px) {
  .vc-card { padding: 12px; }
  .vc-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
  .vc-kpi { padding: 10px; }
  .vc-kpi-val { font-size: 17px; }
  .vc-flow { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
  .vc-node { padding: 8px 10px; }
}
""".strip()

JS = """
document.querySelectorAll('[data-toggle-row]').forEach(function (tr) {
  tr.addEventListener('click', function () {
    var target = document.getElementById(tr.getAttribute('data-toggle-row'));
    if (target) target.classList.toggle('open');
  });
});
document.querySelectorAll('[data-flow-group]').forEach(function (group) {
  var drawer = group.querySelector('.vc-drawer');
  var nodes = group.querySelectorAll('.vc-node');
  nodes.forEach(function (btn) {
    btn.addEventListener('click', function () {
      nodes.forEach(function (n) { n.classList.remove('active'); });
      btn.classList.add('active');
      if (drawer) drawer.textContent = btn.getAttribute('data-detail') || '';
    });
  });
});
""".strip()


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def tone_color(tone: str | None, default: str = "accent") -> str:
    if not tone:
        return TONE_VAR[default]
    return TONE_VAR.get(tone.lower(), TONE_VAR[default])


def fmt_num(value: float, unit: str = "") -> str:
    if abs(value - round(value)) < 1e-6:
        num = f"{int(round(value)):,}"
    elif abs(value) >= 100:
        num = f"{value:,.1f}"
    else:
        num = f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"{num} {unit}".strip() if unit else num


def render_kpis(sec: dict[str, Any]) -> str:
    items = sec.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("kpis section requires non-empty 'items'")
    cards = []
    for item in items:
        color = tone_color(item.get("tone"), "neutral")
        delta_html = ""
        if item.get("delta"):
            delta_html = f'<div class="vc-kpi-delta" style="color:{color}">{esc(item["delta"])}</div>'
        sub_html = ""
        if item.get("sub"):
            sub_html = f'<div class="vc-sub">{esc(item["sub"])}</div>'
        cards.append(
            f'<div class="vc-kpi">'
            f'<div class="vc-kpi-label">{esc(item.get("label", ""))}</div>'
            f'<div class="vc-kpi-val">{esc(item.get("value", ""))}</div>'
            f'{delta_html}{sub_html}</div>'
        )
    return f'<div class="vc-kpis">{"".join(cards)}</div>'


def render_before_after(sec: dict[str, Any]) -> str:
    rows = sec.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("before_after section requires non-empty 'rows'")
    lower_better = bool(sec.get("lower_is_better", True))
    html_rows = []
    for row in rows:
        before = float(row["before"])
        after = float(row["after"])
        unit = str(row.get("unit", ""))
        peak = max(before, after, 1e-9)
        b_pct = max(2.0, min(100.0, (before / peak) * 100.0))
        a_pct = max(2.0, min(100.0, (after / peak) * 100.0))
        improved = (after < before) if lower_better else (after > before)
        time_units = {"s", "ms", "us", "ns", "min", "m", "h", "cpu-s", "sec"}
        if before > 0 and after > 0 and lower_better and before / after >= 2.0:
            suffix = "faster" if unit.strip().lower() in time_units else "smaller"
            delta_txt = f"{before / after:.1f}x {suffix}"
        elif before > 0:
            pct = ((after - before) / before) * 100.0
            delta_txt = f"{pct:+.1f}%"
        else:
            delta_txt = "changed"
        badge_color = tone_color("good" if improved else "warn")
        note_html = f'<div class="vc-note">{esc(row["note"])}</div>' if row.get("note") else ""
        html_rows.append(
            f'<div class="vc-row">'
            f'<div class="vc-row-top">'
            f'<span class="vc-row-label">{esc(row.get("label", ""))}</span>'
            f'<span class="vc-row-nums">'
            f'<span class="vc-muted">{esc(fmt_num(before, unit))}</span>'
            f'<span class="vc-muted">&rarr;</span>'
            f'<strong>{esc(fmt_num(after, unit))}</strong>'
            f'<span class="vc-badge" style="color:{badge_color}">{esc(delta_txt)}</span>'
            f'</span></div>'
            f'<div class="vc-pair">'
            f'<div class="vc-pair-line"><span class="vc-pair-tag">Before</span>'
            f'<div class="vc-track"><div class="vc-fill" style="width:{b_pct:.1f}%;background:var(--muted-foreground,#71717a);opacity:0.55"></div></div></div>'
            f'<div class="vc-pair-line"><span class="vc-pair-tag">After</span>'
            f'<div class="vc-track"><div class="vc-fill" style="width:{a_pct:.1f}%;background:{badge_color}"></div></div></div>'
            f'</div>{note_html}</div>'
        )
    return wrap_card(sec, f'<div class="vc-rows">{"".join(html_rows)}</div>')


def render_bars(sec: dict[str, Any]) -> str:
    rows = sec.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("bars section requires non-empty 'rows'")
    peak = max(max(float(r["value"]) for r in rows), 1e-9)
    html_rows = []
    for idx, row in enumerate(rows):
        val = float(row["value"])
        unit = str(row.get("unit", ""))
        pct = max(2.0, min(100.0, (val / peak) * 100.0))
        default_tone = f"chart-{(idx % 6) + 1}"
        color = tone_color(row.get("tone"), default_tone)
        sub = f' <span class="vc-muted">({esc(row["sub"])})</span>' if row.get("sub") else ""
        html_rows.append(
            f'<div class="vc-row">'
            f'<div class="vc-row-top">'
            f'<span class="vc-row-label">{esc(row.get("label", ""))}</span>'
            f'<span class="vc-row-nums"><strong>{esc(fmt_num(val, unit))}</strong>{sub}</span>'
            f'</div>'
            f'<div class="vc-track"><div class="vc-fill" style="width:{pct:.1f}%;background:{color}"></div></div>'
            f'</div>'
        )
    return wrap_card(sec, f'<div class="vc-rows">{"".join(html_rows)}</div>')


def pill_tone(text: str) -> str:
    low = text.strip().lower()
    if low in ("low", "pass", "done", "ok", "good", "clean", "green"):
        return tone_color("good")
    if low in ("medium", "med", "warn", "hold", "pending", "review"):
        return tone_color("warn")
    if low in ("high", "fail", "bad", "blocked", "conflict"):
        return tone_color("bad")
    return tone_color("info")


def render_ranked_table(sec: dict[str, Any], sec_idx: int) -> str:
    cols = sec.get("columns")
    rows = sec.get("rows")
    if not isinstance(cols, list) or not cols or not isinstance(rows, list):
        raise ValueError("ranked_table section requires 'columns' and 'rows'")
    pill_cols = set(sec.get("pill_columns") or [])
    mono_cols = set(sec.get("mono_columns") or [])
    thead = "".join(f"<th>{esc(c)}</th>" for c in cols)
    tbody_parts = []
    for r_idx, row in enumerate(rows):
        cells = row.get("cells") if isinstance(row, dict) else row
        detail = row.get("detail") if isinstance(row, dict) else None
        if not isinstance(cells, list):
            raise ValueError("ranked_table row must be a list or {cells, detail}")
        tds = []
        for c_idx, cell in enumerate(cells):
            cls = ' class="vc-mono"' if c_idx in mono_cols else ""
            if c_idx in pill_cols:
                color = pill_tone(str(cell))
                tds.append(f'<td><span class="vc-pill" style="color:{color}">{esc(cell)}</span></td>')
            else:
                tds.append(f"<td{cls}>{esc(cell)}</td>")
        if detail:
            row_id = f"vc-det-{sec_idx}-{r_idx}"
            tbody_parts.append(f'<tr class="vc-row-btn" data-toggle-row="{row_id}">{"".join(tds)}</tr>')
            tbody_parts.append(
                f'<tr class="vc-detail-row" id="{row_id}"><td class="vc-detail-cell" colspan="{len(cols)}">{esc(detail)}</td></tr>'
            )
        else:
            tbody_parts.append(f"<tr>{''.join(tds)}</tr>")
    body = f'<div class="vc-table-wrap"><table class="vc-table"><thead><tr>{thead}</tr></thead><tbody>{"".join(tbody_parts)}</tbody></table></div>'
    return wrap_card(sec, body)


def render_flow(sec: dict[str, Any]) -> str:
    nodes = sec.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("flow section requires non-empty 'nodes'")
    parts = []
    first_detail = ""
    for idx, node in enumerate(nodes):
        detail = str(node.get("detail") or node.get("summary") or "")
        if idx == 0:
            first_detail = detail
        active_cls = " active" if idx == 0 and detail else ""
        role_txt = esc(node.get("role") or "step")
        badge_html = ""
        if node.get("badge"):
            color = tone_color(node.get("tone"), "info")
            badge_html = f'<div class="vc-node-badge"><span class="vc-pill" style="color:{color}">{esc(node["badge"])}</span></div>'
        parts.append(
            f'<button type="button" class="vc-node{active_cls}" data-detail="{esc(detail)}">'
            f'<div class="vc-node-top"><span class="vc-node-role">{role_txt}</span><span class="vc-node-idx">{idx + 1:02d}</span></div>'
            f'<div class="vc-node-title">{esc(node.get("title", ""))}</div>'
            f'{badge_html}</button>'
        )
    drawer_html = f'<div class="vc-drawer">{esc(first_detail)}</div>' if any(n.get("detail") or n.get("summary") for n in nodes) else ""
    body = f'<div data-flow-group><div class="vc-flow">{"".join(parts)}</div>{drawer_html}</div>'
    return wrap_card(sec, body)


def render_images(sec: dict[str, Any]) -> str:
    items = sec.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("images section requires non-empty 'items'")
    boxes = []
    for item in items:
        src = str(item.get("path") or item.get("src") or "")
        if not src:
            raise ValueError("image item requires 'path'")
        cap = esc(item.get("caption", ""))
        badge = ""
        if item.get("badge"):
            color = pill_tone(str(item["badge"]))
            badge = f' <span class="vc-pill" style="color:{color}">{esc(item["badge"])}</span>'
        boxes.append(
            f'<div class="vc-img-box"><img src="{esc(src)}" alt="{cap}">'
            f'<div class="vc-img-cap">{cap}{badge}</div></div>'
        )
    return wrap_card(sec, f'<div class="vc-images">{"".join(boxes)}</div>')


def wrap_card(sec: dict[str, Any], inner: str) -> str:
    title = sec.get("title")
    sub = sec.get("subtitle")
    head = ""
    if title or sub:
        t_html = f'<div class="vc-title">{esc(title)}</div>' if title else ""
        s_html = f'<div class="vc-sub">{esc(sub)}</div>' if sub else ""
        head = f'<div class="vc-head">{t_html}{s_html}</div>'
    footer = f'<div class="vc-note">{esc(sec["note"])}</div>' if sec.get("note") else ""
    return f'<section class="vc-card">{head}{inner}{footer}</section>'


def render_document(spec: dict[str, Any]) -> str:
    sections = spec.get("sections")
    if sections is None and "type" in spec:
        sections = [spec]
    if not isinstance(sections, list) or not sections:
        raise ValueError("spec must define a non-empty 'sections' list or a single section with 'type'")

    rendered = []
    for idx, sec in enumerate(sections):
        if not isinstance(sec, dict):
            raise ValueError(f"section {idx} must be an object")
        kind = sec.get("type")
        if kind == "kpis":
            rendered.append(render_kpis(sec))
        elif kind == "before_after":
            rendered.append(render_before_after(sec))
        elif kind == "bars":
            rendered.append(render_bars(sec))
        elif kind == "ranked_table":
            rendered.append(render_ranked_table(sec, idx))
        elif kind == "flow":
            rendered.append(render_flow(sec))
        elif kind == "images":
            rendered.append(render_images(sec))
        else:
            raise ValueError(f"unsupported section type: {kind!r}")

    return (
        "<!doctype html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f"<style>\n{CSS}\n</style>\n</head>\n<body>\n"
        f'<div class="vc-stack">{"".join(rendered)}</div>\n'
        f"<script>\n{JS}\n</script>\n</body>\n</html>\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--in", dest="in_path", type=Path, default=None, help="JSON input path (default stdin)")
    parser.add_argument("--out", dest="out_path", type=Path, default=None, help="HTML output path (default stdout)")
    args = parser.parse_args(argv)

    try:
        raw = args.in_path.read_text(encoding="utf-8") if args.in_path else sys.stdin.read()
        spec = json.loads(raw)
        if not isinstance(spec, dict):
            raise ValueError("top-level JSON must be an object")
        doc = render_document(spec)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"visual_card: {exc}", file=sys.stderr)
        return 2

    if args.out_path:
        args.out_path.parent.mkdir(parents=True, exist_ok=True)
        args.out_path.write_text(doc, encoding="utf-8")
    else:
        sys.stdout.write(doc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
