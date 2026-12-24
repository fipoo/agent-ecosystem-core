#!/usr/bin/env python3
"""Render AEC skill visuals and the master architecture poster from the live skill inventory."""
from __future__ import annotations

import json
import subprocess
import sys
import textwrap
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "images-render"
W, H = 3000, 2200
BG = "#f4f8fc"
INK = "#142d4e"
MUTED = "#526d8a"
TEAL = "#087f80"
PALETTE = ["#d9f1ed", "#e0eafe", "#fff0d7", "#eee5fa", "#dcf2e5"]

GROUPS = [
    ("AEC engineering workflows", [
        "aec-product-requirements", "aec-project-discovery", "aec-architecture",
        "aec-engineering-governance", "aec-implementation", "aec-quality-assurance",
        "aec-release-readiness", "aec-security-performance", "aec-uiux-browser",
        "aec-desktop-bridge", "aec-image-generation",
    ]),
    ("Conversation, planning & coordination", [
        "aec-context-efficiency",
        "using-superpowers", "brainstorming", "writing-plans", "executing-plans",
        "dispatching-parallel-agents", "subagent-driven-development", "using-git-worktrees",
    ]),
    ("Building, debugging & review", [
        "ponytail", "antislop", "mattpocock-diagnosing-bugs", "systematic-debugging",
        "test-driven-development", "receiving-code-review", "requesting-code-review",
        "verification-before-completion", "finishing-a-development-branch", "design-taste-frontend",
    ]),
    ("Skill authoring & developer tools", [
        "writing-skills", "graphify", "cli-hub-meta-skill", "diagnosing-superpowers",
        "aec-career-profile",
    ]),
]

FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
def font(size: int, bold: bool = False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(FONT_DIR / name), size)


def wrap_name(name: str, limit: int = 32) -> list[str]:
    words = name.split("-")
    lines, line = [], ""
    for word in words:
        trial = (line + "-" if line else "") + word
        if len(trial) > limit and line:
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines


def round_box(draw, xy, fill, outline=INK, radius=28, width=4):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def draw_catalog(skills: set[str], svg_path: Path, png_path: Path):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((100, 65), "AEC · SKILL ARCHITECTURE", font=font(40, True), fill=TEAL)
    d.text((100, 125), "All installed skill workflows", font=font(74, True), fill=INK)
    d.text((100, 220), f"{len(skills)} skills · grouped by purpose · selected by the active client per request", font=font(34), fill=MUTED)

    # Request routing strip
    x0, y0, box_w, box_h, gap = 100, 315, 660, 210, 60
    route = [
        ("1  USER REQUEST", "Goal · context · constraints"),
        ("2  ACTIVE CLIENT", "Reads project rules and discovers skills"),
        ("3  MATCHED SKILLS", "Prompt intent · up to five relevant routes"),
        ("4  VERIFIED RESULT", "Uses available tools; checks evidence"),
    ]
    for i, (title, sub) in enumerate(route):
        x = x0 + i * (box_w + gap)
        round_box(d, (x, y0, x + box_w, y0 + box_h), ["#e0eafe", "#e0eafe", "#d9f1ed", "#dcf2e5"][i])
        d.text((x + 28, y0 + 32), title, font=font(30, True), fill=INK)
        for j, line in enumerate(textwrap.wrap(sub, width=40)):
            d.text((x + 28, y0 + 98 + j * 38), line, font=font(24), fill=MUTED)
        if i < 3:
            ax = x + box_w + 8
            d.line((ax, y0 + 105, ax + gap - 16, y0 + 105), fill=TEAL, width=8)
            d.polygon([(ax + gap - 16, y0 + 93), (ax + gap, y0 + 105), (ax + gap - 16, y0 + 117)], fill=TEAL)

    # Catalog cards, two columns
    cards = []
    for title, names in GROUPS:
        filtered = [n for n in names if n in skills]
        if filtered:
            cards.append((title, filtered))
    cards.extend(("Other discovered skills", [s]) for s in sorted(skills - {n for _, ns in GROUPS for n in ns}))
    cols = 2
    card_w, card_h, card_gap_x, card_gap_y = 1370, 700, 60, 48
    start_x, start_y = 100, 620
    for idx, (title, names) in enumerate(cards):
        col, row = idx % cols, idx // cols
        x, y = start_x + col * (card_w + card_gap_x), start_y + row * (card_h + card_gap_y)
        color = PALETTE[idx % len(PALETTE)]
        round_box(d, (x, y, x + card_w, y + card_h), color)
        d.text((x + 34, y + 28), f"{title} · {len(names)}", font=font(34, True), fill=INK)
        d.line((x + 34, y + 88, x + card_w - 34, y + 88), fill="#9bb1c7", width=2)
        cols_in = 2 if len(names) > 6 else 1
        item_w = (card_w - 90) // cols_in
        for nidx, name in enumerate(names):
            c, r = nidx % cols_in, nidx // cols_in
            tx, ty = x + 40 + c * item_w, y + 115 + r * 88
            round_box(d, (tx, ty, tx + item_w - 18, ty + 68), "#ffffff", outline="#b5c5d5", radius=16, width=2)
            lines = wrap_name(name, 29 if cols_in == 2 else 43)
            if len(lines) == 1:
                d.text((tx + 14, ty + 20), lines[0], font=font(22, True), fill=INK)
            else:
                d.text((tx + 14, ty + 9), lines[0], font=font(20, True), fill=INK)
                d.text((tx + 14, ty + 38), "-" + lines[1], font=font(20, True), fill=INK)

    footer_y = H - 110
    d.text((100, footer_y), "Routing is decided for each task. Installation order is not priority; the active client controls activation and available tools.", font=font(25), fill=MUTED)
    img.save(png_path, optimize=True)

    # SVG editable companion (same content, vector text/cards)
    esc = escape
    elems = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
             f'<rect width="100%" height="100%" fill="{BG}"/>',
             f'<text x="100" y="100" font-size="40" font-weight="700" fill="{TEAL}">AEC · SKILL ARCHITECTURE</text>',
             f'<text x="100" y="190" font-size="74" font-weight="700" fill="{INK}">All installed skill workflows</text>',
             f'<text x="100" y="260" font-size="34" fill="{MUTED}">{len(skills)} skills · grouped by purpose · selected by the active client per request</text>']
    for i, (title, sub) in enumerate(route):
        x = x0 + i * (box_w + gap)
        fill = ["#e0eafe", "#e0eafe", "#d9f1ed", "#dcf2e5"][i]
        elems += [f'<rect x="{x}" y="{y0}" width="{box_w}" height="{box_h}" rx="28" fill="{fill}" stroke="{INK}" stroke-width="4"/>',
                  f'<text x="{x+28}" y="{y0+67}" font-size="30" font-weight="700" fill="{INK}">{esc(title)}</text>']
        elems.extend(f'<text x="{x+28}" y="{y0+130+j*32}" font-size="23" fill="{MUTED}">{esc(line)}</text>' for j, line in enumerate(textwrap.wrap(sub, width=30)))
        if i < 3:
            elems.append(f'<path d="M{x+box_w+8} {y0+105} H{x+box_w+gap-8}" stroke="{TEAL}" stroke-width="8" marker-end="url(#arrow)"/>')
    elems.insert(1, '<defs><marker id="arrow" markerWidth="12" markerHeight="12" refX="10" refY="6" orient="auto"><path d="M0 0 L12 6 L0 12 z" fill="#087f80"/></marker></defs>')
    for idx, (title, names) in enumerate(cards):
        col, row = idx % 2, idx // 2
        x, y = start_x + col*(card_w+card_gap_x), start_y + row*(card_h+card_gap_y)
        elems.append(f'<rect x="{x}" y="{y}" width="{card_w}" height="{card_h}" rx="28" fill="{PALETTE[idx%len(PALETTE)]}" stroke="{INK}" stroke-width="4"/>')
        elems.append(f'<text x="{x+34}" y="{y+64}" font-size="34" font-weight="700" fill="{INK}">{esc(title)} · {len(names)}</text>')
        cols_in = 2 if len(names) > 6 else 1
        item_w = (card_w - 90)//cols_in
        for nidx, name in enumerate(names):
            c, r = nidx % cols_in, nidx // cols_in
            tx, ty = x+40+c*item_w, y+115+r*88
            elems += [f'<rect x="{tx}" y="{ty}" width="{item_w-18}" height="68" rx="16" fill="#fff" stroke="#b5c5d5" stroke-width="2"/>',
                      f'<text x="{tx+14}" y="{ty+43}" font-size="21" font-weight="700" fill="{INK}">{esc(name)}</text>']
    elems.append(f'<text x="100" y="{H-60}" font-size="25" fill="{MUTED}">Routing is decided for each task. Installation order is not priority; the active client controls activation and available tools.</text>')
    elems.append('</svg>')
    svg_path.write_text('\n'.join(elems), encoding='utf-8')


def draw_flow(svg_path: Path, png_path: Path, gif_path: Path):
    fw, fh = 1920, 1080
    steps = [
        ("Read context", "Project instructions and user goal", "#e0eafe"),
        ("Match skills", "Task trigger, scope, and process dependencies", "#d9f1ed"),
        ("Work in order", "Required process first; domain workflow next", "#fff0d7"),
        ("Verify and report", "Evidence, limits, and handoff", "#dcf2e5"),
    ]
    def make_frame(active: int):
        im = Image.new("RGB", (fw, fh), BG); dr = ImageDraw.Draw(im)
        dr.text((90, 55), "AEC · PER-REQUEST SKILL ROUTING", font=font(32, True), fill=TEAL)
        dr.text((90, 110), "How the active client chooses and uses skills", font=font(52, True), fill=INK)
        dr.text((90, 185), "Each request gets a fresh match. Installed order does not control priority.", font=font(27), fill=MUTED)
        top, bw, bh, gapx = 340, 390, 230, 70
        for i, (title, sub, fill) in enumerate(steps):
            x = 90 + i*(bw+gapx)
            active_fill = "#b7e5dd" if i == active else fill
            width = 7 if i == active else 3
            round_box(dr, (x, top, x+bw, top+bh), active_fill, outline=TEAL if i == active else INK, radius=24, width=width)
            dr.text((x+24, top+34), title, font=font(29, True), fill=INK)
            for j, line in enumerate(textwrap.wrap(sub, width=31)):
                dr.text((x+24, top+96+j*38), line, font=font(21), fill=MUTED)
            if i < 3:
                dr.line((x+bw+10, top+115, x+bw+gapx-15, top+115), fill=TEAL, width=7)
                dr.polygon([(x+bw+gapx-15,top+103),(x+bw+gapx,top+115),(x+bw+gapx-15,top+127)], fill=TEAL)
        # selection rules and honest capability boundary
        round_box(dr, (140, 700, 1780, 940), "#ffffff", outline="#b5c5d5", radius=24, width=3)
        dr.text((180, 740), "Selection rules", font=font(30, True), fill=INK)
        rules = ["• Follow applicable project and system instructions", "• Select skills by task relevance; run prerequisite process skills first", "• Use tools only when this client session exposes them and permissions allow"]
        for j, text in enumerate(rules): dr.text((185, 798+j*43), text, font=font(23), fill=MUTED)
        dr.text((140, 1000), "AEC documents workflows and manages local skill files; the client owns activation and tool access.", font=font(22), fill=MUTED)
        return im
    frames = [make_frame(i) for i in range(4)]
    frames[0].save(png_path, optimize=True)
    # SVG source, editable and legible at any size
    elems = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{fw}" height="{fh}" viewBox="0 0 {fw} {fh}"><rect width="100%" height="100%" fill="{BG}"/>',
             f'<text x="90" y="90" font-size="32" font-weight="700" fill="{TEAL}">AEC · PER-REQUEST SKILL ROUTING</text>',
             f'<text x="90" y="165" font-size="52" font-weight="700" fill="{INK}">How the active client chooses and uses skills</text>',
             f'<text x="90" y="230" font-size="27" fill="{MUTED}">Each request gets a fresh match. Installed order does not control priority.</text>']
    for i, (title, sub, fill) in enumerate(steps):
        x, y = 90+i*(390+70), 340
        elems += [f'<rect x="{x}" y="{y}" width="390" height="230" rx="24" fill="{fill}" stroke="{INK}" stroke-width="3"/>',
                  f'<text x="{x+24}" y="{y+75}" font-size="29" font-weight="700" fill="{INK}">{escape(title)}</text>']
        elems.extend(f'<text x="{x+24}" y="{y+135+j*32}" font-size="21" fill="{MUTED}">{escape(line)}</text>' for j, line in enumerate(textwrap.wrap(sub, width=30)))
        if i < 3: elems.append(f'<path d="M{x+400} 455 H{x+445}" stroke="{TEAL}" stroke-width="7" marker-end="url(#arr)"/>')
    elems.insert(1,'<defs><marker id="arr" markerWidth="12" markerHeight="12" refX="10" refY="6" orient="auto"><path d="M0 0 L12 6 L0 12z" fill="#087f80"/></marker></defs>')
    elems += ['<rect x="140" y="700" width="1640" height="240" rx="24" fill="#fff" stroke="#b5c5d5" stroke-width="3"/>',
              '<text x="180" y="755" font-size="30" font-weight="700" fill="#142d4e">Selection rules</text>',
              '<text x="185" y="815" font-size="23" fill="#526d8a">• Follow applicable project and system instructions</text>',
              '<text x="185" y="860" font-size="23" fill="#526d8a">• Select skills by task relevance; run prerequisite process skills first</text>',
              '<text x="185" y="905" font-size="23" fill="#526d8a">• Use tools only when this client session exposes them and permissions allow</text>',
              '<text x="140" y="1000" font-size="22" fill="#526d8a">AEC documents workflows and manages local skill files; the client owns activation and tool access.</text>', '</svg>']
    svg_path.write_text('\n'.join(elems), encoding='utf-8')
    frames[0].save(gif_path, save_all=True, append_images=frames[1:], duration=850, loop=0, optimize=True)


def draw_prompt_flow(svg_path: Path, png_path: Path, gif_path: Path):
    """Render the end-to-end lifecycle of one prompt in the active client."""
    pw, ph = 2240, 1470
    stages = [
        ("Prompt received", "Identify the user's problem, desired outcome, constraints, and proof of success", "#e0eafe"),
        ("Graphify first", "Read control instructions, query the selected project's external graph, then verify claims against primary sources", "#e0eafe"),
        ("Verify + route", "Read canonical memory after Graphify; load only the relevant skills in workflow order", "#d9f1ed"),
        ("Coordinator plans", "Keep the active session model; choose solo, independent, or sequential work and ask only critical questions", "#fff0d7"),
        ("Native workers", "Use at most three independent workers; optional worker model pin; permissions stay inherited", "#eee5fa"),
        ("Test + sync", "Finish each task, run focused tests, fix and retest failures, then update affected docs and Graphify", "#dcf2e5"),
        ("Report + next task", "Prepare the next task only after the current task is tested and synchronized; report evidence and open limits", "#d9f1ed"),
    ]
    top_x = [80, 610, 1140, 1670]
    bottom_x = [1620, 860, 60]
    card_w, card_h = 480, 290
    top_y, bottom_y = 340, 870

    def draw_frame(active: int):
        im = Image.new("RGB", (pw, ph), BG)
        dr = ImageDraw.Draw(im)
        dr.text((90, 52), "AEC · PROMPT EXECUTION", font=font(34, True), fill=TEAL)
        dr.text((90, 116), "What happens while your prompt is running", font=font(58, True), fill=INK)
        dr.text((90, 205), "Coordinator queries Graphify first, delegates through native client controls, tests and syncs before handoff.", font=font(27), fill=MUTED)

        # Flow connectors: four steps across the top, then three back across the bottom.
        mid_top = top_y + card_h // 2
        for i in range(3):
            x1 = top_x[i] + card_w + 2
            x2 = top_x[i + 1] - 2
            dr.line((x1, mid_top, x2, mid_top), fill=TEAL, width=8)
            dr.polygon([(x2-16, mid_top-13), (x2, mid_top), (x2-16, mid_top+13)], fill=TEAL)
        # Turn down from coordination into tool execution.
        p4x = top_x[3] + card_w // 2
        p5x = bottom_x[0] + card_w // 2
        dr.line((p4x, top_y + card_h + 8, p4x, bottom_y - 56), fill=TEAL, width=8)
        dr.line((p4x, bottom_y - 56, p5x, bottom_y - 56), fill=TEAL, width=8)
        dr.line((p5x, bottom_y - 56, p5x, bottom_y + 2), fill=TEAL, width=8)
        dr.polygon([(p5x-13, bottom_y-14), (p5x, bottom_y+2), (p5x+13, bottom_y-14)], fill=TEAL)
        mid_bottom = bottom_y + card_h // 2
        for i in range(1):
            x1 = bottom_x[i]
            x2 = bottom_x[i + 1] + card_w - 14
            dr.line((x1, mid_bottom, x2, mid_bottom), fill=TEAL, width=8)
            dr.polygon([(x2+16, mid_bottom-13), (x2, mid_bottom), (x2+16, mid_bottom+13)], fill=TEAL)

        # Review gate: a pass proceeds to the response; a failure loops to coordination.
        gate_x, gate_y, gate_w, gate_h = 690, mid_bottom, 82, 70
        diamond = [(gate_x, gate_y-gate_h), (gate_x+gate_w, gate_y),
                   (gate_x, gate_y+gate_h), (gate_x-gate_w, gate_y)]
        dr.line((bottom_x[1], mid_bottom, gate_x+gate_w, mid_bottom), fill=TEAL, width=8)
        dr.polygon([(gate_x+gate_w+16, mid_bottom-13), (gate_x+gate_w, mid_bottom),
                    (gate_x+gate_w+16, mid_bottom+13)], fill=TEAL)
        dr.polygon(diamond, fill="#ffffff", outline=TEAL, width=5)
        dr.text((gate_x-31, gate_y-20), "PASS?", font=font(20, True), fill=INK)
        dr.text((bottom_x[2]+card_w+6, gate_y-24), "YES", font=font(18, True), fill=TEAL)
        dr.line((gate_x-gate_w, mid_bottom, bottom_x[2]+card_w+2, mid_bottom), fill=TEAL, width=8)
        yes_tip = bottom_x[2] + card_w
        dr.polygon([(yes_tip+16, mid_bottom-13), (yes_tip, mid_bottom),
                    (yes_tip+16, mid_bottom+13)], fill=TEAL)
        dr.text((gate_x+20, gate_y+gate_h+22), "NO", font=font(18, True), fill="#b2542d")
        loop_y, loop_x, step4_y = 1280, 2190, top_y+card_h//2
        dr.line((gate_x, gate_y+gate_h, gate_x, loop_y), fill="#b2542d", width=7)
        dr.line((gate_x, loop_y, loop_x, loop_y), fill="#b2542d", width=7)
        dr.line((loop_x, loop_y, loop_x, step4_y), fill="#b2542d", width=7)
        dr.line((loop_x, step4_y, top_x[3]+card_w+2, step4_y), fill="#b2542d", width=7)
        dr.polygon([(top_x[3]+card_w+18, step4_y-13),
                    (top_x[3]+card_w+2, step4_y),
                    (top_x[3]+card_w+18, step4_y+13)], fill="#b2542d")
        dr.text((loop_x-155, loop_y+16), "REWORK → STEP 4", font=font(18, True), fill="#b2542d")

        for i, (title, sub, fill) in enumerate(stages):
            x = top_x[i] if i < 4 else bottom_x[i - 4]
            y = top_y if i < 4 else bottom_y
            focused = i == active
            box_fill = "#b7e5dd" if focused else fill
            round_box(dr, (x, y, x+card_w, y+card_h), box_fill,
                      outline=TEAL if focused else INK, radius=26, width=8 if focused else 3)
            dr.text((x+28, y+34), f"{i+1:02d}  {title}", font=font(30, True), fill=INK)
            for j, line in enumerate(textwrap.wrap(sub, width=34)):
                dr.text((x+28, y+112+j*42), line, font=font(24), fill=MUTED)

        dr.text((90, 1410), "AEC supplies role guidance; the active client owns model precedence, skill activation, tools, permissions, and execution.", font=font(25), fill=MUTED)
        return im

    frames = [draw_frame(i) for i in range(len(stages))]
    frames[0].save(png_path, optimize=True)
    frames[0].save(gif_path, save_all=True, append_images=frames[1:], duration=900, loop=0, optimize=True)

    elems = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{pw}" height="{ph}" viewBox="0 0 {pw} {ph}"><rect width="100%" height="100%" fill="{BG}"/>',
             '<defs><marker id="prompt-arrow" markerWidth="14" markerHeight="14" refX="12" refY="7" orient="auto"><path d="M0 0 L14 7 L0 14z" fill="#087f80"/></marker></defs>',
             f'<text x="90" y="92" font-size="34" font-weight="700" fill="{TEAL}">AEC · PROMPT EXECUTION</text>',
             f'<text x="90" y="178" font-size="58" font-weight="700" fill="{INK}">What happens while your prompt is running</text>',
             f'<text x="90" y="248" font-size="27" fill="{MUTED}">Coordinator queries Graphify first, delegates through native client controls, tests and syncs before handoff.</text>']
    mid_top = top_y + card_h // 2
    for i in range(3):
        x1, x2 = top_x[i] + card_w + 2, top_x[i+1] - 2
        elems.append(f'<path d="M{x1} {mid_top} H{x2}" stroke="{TEAL}" stroke-width="8" marker-end="url(#prompt-arrow)"/>')
    p4x, p5x = top_x[3]+card_w//2, bottom_x[0]+card_w//2
    elems.append(f'<path d="M{p4x} {top_y+card_h+8} V{bottom_y-56} H{p5x} V{bottom_y+2}" fill="none" stroke="{TEAL}" stroke-width="8" marker-end="url(#prompt-arrow)"/>')
    mid_bottom = bottom_y + card_h//2
    for i in range(1):
        x1, x2 = bottom_x[i], bottom_x[i+1]+card_w-14
        elems.append(f'<path d="M{x1} {mid_bottom} H{x2}" stroke="{TEAL}" stroke-width="8" marker-end="url(#prompt-arrow)"/>')
    gate_x, gate_y, gate_w, gate_h = 690, mid_bottom, 82, 70
    elems.append(f'<path d="M{bottom_x[1]} {mid_bottom} H{gate_x+gate_w}" stroke="{TEAL}" stroke-width="8" marker-end="url(#prompt-arrow)"/>')
    elems.append(f'<polygon points="{gate_x},{gate_y-gate_h} {gate_x+gate_w},{gate_y} {gate_x},{gate_y+gate_h} {gate_x-gate_w},{gate_y}" fill="#fff" stroke="{TEAL}" stroke-width="5"/>')
    elems.append(f'<text x="{gate_x-31}" y="{gate_y+8}" font-size="20" font-weight="700" fill="{INK}">PASS?</text>')
    elems.append(f'<path d="M{gate_x-gate_w} {mid_bottom} H{bottom_x[2]+card_w+2}" stroke="{TEAL}" stroke-width="8" marker-end="url(#prompt-arrow)"/>')
    elems.append(f'<text x="{bottom_x[2]+card_w+6}" y="{gate_y-4}" font-size="18" font-weight="700" fill="{TEAL}">YES</text>')
    elems.append(f'<text x="{gate_x+20}" y="{gate_y+gate_h+24}" font-size="18" font-weight="700" fill="#b2542d">NO</text>')
    loop_y, loop_x, step4_y = 1280, 2190, top_y+card_h//2
    elems.append(f'<path d="M{gate_x} {gate_y+gate_h} V{loop_y} H{loop_x} V{step4_y} H{top_x[3]+card_w+2}" fill="none" stroke="#b2542d" stroke-width="7" marker-end="url(#prompt-arrow)"/>')
    elems.append(f'<text x="{loop_x-155}" y="{loop_y+28}" font-size="18" font-weight="700" fill="#b2542d">REWORK → STEP 4</text>')
    for i, (title, sub, fill) in enumerate(stages):
        x = top_x[i] if i < 4 else bottom_x[i-4]
        y = top_y if i < 4 else bottom_y
        elems.append(f'<rect x="{x}" y="{y}" width="{card_w}" height="{card_h}" rx="26" fill="{fill}" stroke="{INK}" stroke-width="3"/>')
        elems.append(f'<text x="{x+28}" y="{y+72}" font-size="30" font-weight="700" fill="{INK}">{i+1:02d}  {escape(title)}</text>')
        elems.extend(f'<text x="{x+28}" y="{y+145+j*42}" font-size="24" fill="{MUTED}">{escape(line)}</text>' for j, line in enumerate(textwrap.wrap(sub, width=34)))
    elems.append(f'<text x="90" y="1410" font-size="25" fill="{MUTED}">AEC supplies role guidance; the active client owns model precedence, skill activation, tools, permissions, and execution.</text>')
    elems.append('</svg>')
    svg_path.write_text('\n'.join(elems), encoding='utf-8')


def draw_master_architecture(skills: set[str], path: Path):
    """Render one detailed poster combining AEC's component and runtime views."""
    w, h = 3600, 3100
    im = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(im)
    title_font, section_font = font(68, True), font(31, True)
    card_font, body_font, small_font = font(25, True), font(23), font(20)

    def panel(box, title, fill="#ffffff"):
        x1, y1, x2, y2 = box
        round_box(d, box, fill, outline="#9bb1c7", radius=24, width=3)
        d.text((x1 + 28, y1 + 20), title, font=section_font, fill=INK)
        d.line((x1 + 28, y1 + 70, x2 - 28, y1 + 70), fill="#b5c5d5", width=2)

    def text_block(x, y, title, body, width=45, f=body_font, step=39):
        d.text((x, y), title, font=card_font, fill=INK)
        for i, line in enumerate(textwrap.wrap(body, width=width, break_long_words=False)):
            d.text((x, y + 43 + i * step), line, font=f, fill=MUTED)

    def arrow(x1, y, x2):
        d.line((x1, y, x2, y), fill=TEAL, width=7)
        d.polygon([(x2 - 15, y - 11), (x2, y), (x2 - 15, y + 11)], fill=TEAL)

    d.text((90, 45), "AEC · MASTER ARCHITECTURE", font=font(38, True), fill=TEAL)
    d.text((90, 105), "One map of components, boundaries, and workflows", font=title_font, fill=INK)
    d.text((90, 195), "Combines the system overview, component map, runtime, skill routing, prompt lifecycle, and QA/reporting diagrams.", font=font(29), fill=MUTED)

    panel((80, 270, 3520, 820), "1 · SYSTEM CONTEXT & TRUST BOUNDARIES", "#f8fbff")
    text_block(125, 365, "USER + ACTIVE CLIENT", "User sends a request. Codex or another active client reads instructions and discovers skill links.", 40)
    arrow(760, 445, 875)
    text_block(920, 365, "AEC LOCAL INSTALLATION", "Core policies · shared skill sources · CLI and scripts · worker roles with optional model pin · project templates", 43)
    text_block(920, 525, "LOCAL EXECUTION", "aec CLI → coordinator guidance → native client workers; session model and inherited permissions remain client-owned", 50, small_font, 30)
    arrow(1740, 445, 1855)
    text_block(1900, 365, "SELECTED PROJECT", "Project commands receive one explicit path. Scan is read-only; init and adopt stay within that target.", 45)
    text_block(2840, 365, "OPTIONAL CLIENT TOOLS", "The active client may use MCP, browser, desktop, or image tools when exposed and permitted. Their target apps and services remain outside AEC.", 38)
    d.rounded_rectangle((125, 690, 3475, 800), radius=18, fill="#e7f3f6", outline=TEAL, width=2)
    d.text((150, 704), "PROJECT MEMORY stays in the project: AGENTS.md / CLAUDE.md + canonical Markdown.", font=font(22, True), fill=INK)
    d.text((150, 743), "GRAPHIFY stays outside the product: default ~/.local/share/ai-engineering/graphs/<key>/graphify-out; if XDG_DATA_HOME is set, use $XDG_DATA_HOME/ai-engineering/graphs/<key>/graphify-out. Key = SHA-256 of canonical project path.", font=font(20), fill=INK)

    panel((80, 860, 3520, 1390), "2 · ONE-PROMPT RUNTIME FLOW")
    stages = [
        ("1 · Prompt", "Goal, constraints, acceptance evidence"), ("2 · Graphify first", "Resolve root; query selected external graph"),
        ("3 · Verify + route", "Check primary sources; load relevant skills"), ("4 · Coordinate", "One owner; up to three independent workers, ordered dependencies"),
        ("5 · Native workers", "Session model; optional worker pin; permissions inherited"), ("6 · Test", "Focused tests after task; fix and retest before handoff"),
        ("7 · Sync", "Update canonical memory and affected external Graphify sources"),
        ("8 · Respond", "Prepare successor after pass; report evidence and limits"),
    ]
    x0, boxw, gap, y, boxh = 115, 390, 32, 990, 235
    fills = ["#e0eafe", "#e0eafe", "#d9f1ed", "#fff0d7", "#eee5fa", "#dcf2e5", "#fff0d7", "#d9f1ed"]
    for i, (head, body) in enumerate(stages):
        x = x0 + i * (boxw + gap)
        round_box(d, (x, y, x + boxw, y + boxh), fills[i], radius=20, width=3)
        d.text((x + 18, y + 22), head, font=card_font, fill=INK)
        for j, line in enumerate(textwrap.wrap(body, 29)):
            d.text((x + 18, y + 78 + j * 30), line, font=font(18), fill=MUTED)
        if i < 7:
            arrow(x + boxw + 4, y + boxh // 2, x + boxw + gap - 4)
    d.text((125, 1280), "PASS → return result", font=small_font, fill=TEAL)
    d.text((850, 1280), "Failed check → use new evidence, repair, and verify again", font=small_font, fill="#b2542d")
    d.text((2280, 1280), "Skills are selected per task; not all run every time.", font=small_font, fill=MUTED)

    panels = [(85, 1440, 1165, 2220), (1260, 1440, 2340, 2220), (2435, 1440, 3515, 2220)]
    panel(panels[0], "3 · CLIENT + SKILL LIFECYCLE", "#e0eafe")
    panel(panels[1], "4 · PROJECT COMMANDS", "#d9f1ed")
    panel(panels[2], "5 · QA, SCORE + REPORT", "#dcf2e5")
    text_block(120, 1540, "CLIENT SETUP", "aec setup / aec sync install worker roles. aec subagent model set/clear pins or restores inheritance.", 49, small_font, 31)
    text_block(120, 1710, "SKILL COMMANDS", "aec skill add NAME URL · update NAME · update-all · remove NAME", 50, small_font, 31)
    text_block(120, 1835, "MANAGED FLOW", "Saved source → validate → stage → backup → update hashes and registry → maintain client discovery links.", 50, small_font, 31)
    text_block(1295, 1540, "SELECT ONE PROJECT PATH", "aec scan PATH inspects without writes; then choose a scoped operation.", 48, small_font, 31)
    text_block(1295, 1700, "NEW PROJECT", "aec init PATH copies a profile only when the target is empty.", 48, small_font, 31)
    text_block(1295, 1830, "EXISTING PROJECT", "aec adopt PATH adds missing profile docs and preserves files; audit PATH checks traceability evidence.", 48, small_font, 31)
    text_block(2470, 1540, "ASSESSMENT", "Requirement criteria + linked evidence + fingerprints.", 45, small_font, 31)
    d.line((3470, 1660, 3470, 1693), fill=TEAL, width=6)
    d.polygon([(3459, 1682), (3470, 1698), (3481, 1682)], fill=TEAL)
    text_block(2470, 1705, "QUALITY ENGINE", "Checks acceptance gates and calculates dimension scores.", 45, small_font, 31)
    d.line((3470, 1810, 3470, 1842), fill=TEAL, width=6)
    d.polygon([(3459, 1831), (3470, 1847), (3481, 1831)], fill=TEAL)
    text_block(2470, 1860, "REPORTS", "Score and status reports summarize evidence; report generation does not silently change requirement states.", 48, small_font, 31)
    d.text((2470, 2135), "Model precedence, client activation, tools, and permissions remain client-owned.", font=small_font, fill=MUTED)

    panel((85, 2265, 3515, 2960), f"6 · INSTALLED SKILL WORKFLOWS · {len(skills)} SKILLS", "#f8fbff")
    groups = [(title, [n for n in names if n in skills]) for title, names in GROUPS]
    groups = [(title, names) for title, names in groups if names]
    extras = sorted(skills - {n for _, names in GROUPS for n in names})
    if extras:
        groups.append(("Other discovered skills", extras))
    gx, gy, gw, gh, ggap = 115, 2370, 810, 510, 35
    for i, (title, names) in enumerate(groups):
        x = gx + i * (gw + ggap)
        round_box(d, (x, gy, x + gw, gy + gh), PALETTE[i % len(PALETTE)], radius=20, width=2)
        d.text((x + 18, gy + 17), f"{title} · {len(names)}", font=font(22, True), fill=INK)
        cols = 2 if len(names) > 7 else 1
        colw = (gw - 40) // cols
        for j, name in enumerate(names):
            col, row = j % cols, j // cols
            label = name if len(name) < 32 else name[:30] + "…"
            d.text((x + 18 + col * colw, gy + 72 + row * 53), "· " + label, font=small_font, fill=INK)
    d.text((90, 3015), "AEC provides workflow guidance and local skill management. The active client owns execution, skill activation, permissions, and available tools.", font=font(24), fill=MUTED)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, optimize=True)
    with Image.open(path) as result:
        assert result.format == "PNG" and result.size == (w, h)


def draw_master_architecture_svg(skills: set[str], path: Path):
    """Write the editable vector companion for the master architecture PNG."""
    w, h = 3600, 3100
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
           f'<rect width="100%" height="100%" fill="{BG}"/>']

    def rect(x, y, width, height, fill, radius=22, stroke="#9bb1c7", sw=3):
        out.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{radius}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def label(x, y, value, size=23, color=INK, bold=False):
        weight = "700" if bold else "400"
        out.append(f'<text x="{x}" y="{y}" font-family="DejaVu Sans,sans-serif" font-size="{size}" font-weight="{weight}" fill="{color}">{escape(value)}</text>')

    def wrapped(x, y, value, width=45, size=23, color=MUTED, step=34):
        for i, line in enumerate(textwrap.wrap(value, width=width, break_long_words=False)):
            label(x, y + i * step, line, size, color)

    def section(box, title, fill="#ffffff"):
        x1, y1, x2, y2 = box
        rect(x1, y1, x2-x1, y2-y1, fill, 24)
        label(x1+28, y1+48, title, 31, INK, True)
        out.append(f'<path d="M{x1+28} {y1+70} H{x2-28}" stroke="#b5c5d5" stroke-width="2"/>')

    def block(x, y, head, body, width=45, size=23, step=34):
        label(x, y, head, 25, INK, True)
        wrapped(x, y+43, body, width, size, MUTED, step)

    def right_arrow(x1, y, x2):
        out.append(f'<path d="M{x1} {y} H{x2}" stroke="{TEAL}" stroke-width="7" marker-end="url(#arrow)"/>')

    label(90, 82, "AEC · MASTER ARCHITECTURE", 38, TEAL, True)
    label(90, 165, "One map of components, boundaries, and workflows", 68, INK, True)
    label(90, 230, "Combines the system overview, component map, runtime, skill routing, prompt lifecycle, and QA/reporting diagrams.", 29, MUTED)
    section((80,270,3520,820),"1 · SYSTEM CONTEXT & TRUST BOUNDARIES","#f8fbff")
    block(125,405,"USER + ACTIVE CLIENT","User sends a request. Codex or another active client reads instructions and discovers skill links.",40)
    right_arrow(760,445,875)
    block(920,405,"AEC LOCAL INSTALLATION","Core policies · shared skill sources · CLI and scripts · worker roles with optional model pin · project templates",43)
    block(920,565,"LOCAL EXECUTION","aec CLI → coordinator guidance → native client workers; session model and inherited permissions remain client-owned",50,20,30)
    right_arrow(1740,445,1855)
    block(1900,405,"SELECTED PROJECT","Project commands receive one explicit path. Scan is read-only; init and adopt stay within that target.",45)
    block(2840,405,"OPTIONAL CLIENT TOOLS","The active client may use MCP, browser, desktop, or image tools when exposed and permitted. Their target apps and services remain outside AEC.",38)
    rect(125,690,3350,110,"#e7f3f6",18,TEAL,2)
    label(150,727,"PROJECT MEMORY stays in the project: AGENTS.md / CLAUDE.md + canonical Markdown.",22,INK,True)
    label(150,770,"GRAPHIFY stays outside the product: default ~/.local/share/ai-engineering/graphs/<key>/graphify-out; if XDG_DATA_HOME is set, use $XDG_DATA_HOME/ai-engineering/graphs/<key>/graphify-out. Key = SHA-256 of canonical project path.",20,INK)

    section((80,860,3520,1390),"2 · ONE-PROMPT RUNTIME FLOW")
    stages=[("1 · Prompt","Goal, constraints, acceptance evidence"),("2 · Graphify first","Resolve root; query selected external graph"),("3 · Verify + route","Check primary sources; load relevant skills"),("4 · Coordinate","One owner; up to three independent workers, ordered dependencies"),("5 · Native workers","Session model; optional worker pin; permissions inherited"),("6 · Test","Focused tests after task; fix and retest before handoff"),("7 · Sync","Update canonical memory and affected external Graphify sources"),("8 · Respond","Prepare successor after pass; report evidence and limits")]
    fills=["#e0eafe","#e0eafe","#d9f1ed","#fff0d7","#eee5fa","#dcf2e5","#fff0d7","#d9f1ed"]
    for i,(head,body) in enumerate(stages):
        x=115+i*422
        rect(x,990,390,235,fills[i],20,INK,3)
        label(x+18,1037,head,25,INK,True)
        wrapped(x+18,1073,body,29,18,MUTED,29)
        if i<7: right_arrow(x+394,1107,x+418)
    label(125,1310,"PASS → return result",20,TEAL,True)
    label(850,1310,"Failed check → use new evidence, repair, and verify again",20,"#b2542d")
    label(2280,1310,"Skills are selected per task; not all run every time.",20,MUTED)

    boxes=[(85,1440,1080,780),(1260,1440,1080,780),(2435,1440,1080,780)]
    section(boxes[0],"3 · CLIENT + SKILL LIFECYCLE","#e0eafe")
    section(boxes[1],"4 · PROJECT COMMANDS","#d9f1ed")
    section(boxes[2],"5 · QA, SCORE + REPORT","#dcf2e5")
    block(120,1580,"CLIENT SETUP","aec setup / aec sync install worker roles. aec subagent model set/clear pins or restores inheritance.",49,20,31)
    block(120,1750,"SKILL COMMANDS","aec skill add NAME URL · update NAME · update-all · remove NAME",50,20,31)
    block(120,1878,"MANAGED FLOW","Saved source → validate → stage → backup → update hashes and registry → maintain client discovery links.",50,20,31)
    block(1295,1580,"SELECT ONE PROJECT PATH","aec scan PATH inspects without writes; then choose a scoped operation.",48,20,31)
    block(1295,1740,"NEW PROJECT","aec init PATH copies a profile only when the target is empty.",48,20,31)
    block(1295,1870,"EXISTING PROJECT","aec adopt PATH adds missing profile docs and preserves files; audit PATH checks traceability evidence.",48,20,31)
    block(2470,1580,"ASSESSMENT","Requirement criteria + linked evidence + fingerprints.",45,20,31)
    out.append(f'<path d="M3470 1660 V1693" stroke="{TEAL}" stroke-width="6" marker-end="url(#arrow)"/>')
    block(2470,1720,"QUALITY ENGINE","Checks acceptance gates and calculates dimension scores.",45,20,31)
    out.append(f'<path d="M3470 1825 V1857" stroke="{TEAL}" stroke-width="6" marker-end="url(#arrow)"/>')
    block(2470,1880,"REPORTS","Score and status reports summarize evidence; report generation does not silently change requirement states.",48,20,31)
    label(2470,2165,"Model precedence, client activation, tools, and permissions remain client-owned.",20,MUTED)

    section((85,2265,3515,2960),f"6 · INSTALLED SKILL WORKFLOWS · {len(skills)} SKILLS","#f8fbff")
    groups=[(title,[n for n in names if n in skills]) for title,names in GROUPS]
    groups=[(title,names) for title,names in groups if names]
    extras=sorted(skills-{n for _,names in GROUPS for n in names})
    if extras: groups.append(("Other discovered skills",extras))
    for i,(title,names) in enumerate(groups):
        x=115+i*845
        rect(x,2370,810,510,PALETTE[i%len(PALETTE)],20,INK,2)
        label(x+18,2417,f"{title} · {len(names)}",22,INK,True)
        cols=2 if len(names)>7 else 1
        for j,name in enumerate(names):
            col,row=j%cols,j//cols
            item=name if len(name)<32 else name[:30]+"…"
            label(x+18+col*((810-40)//cols),2442+row*53,"· "+item,20,INK)
    label(90,3040,"AEC provides workflow guidance and local skill management. The active client owns execution, skill activation, permissions, and available tools.",24,MUTED)
    out.insert(1,'<defs><marker id="arrow" markerWidth="14" markerHeight="14" refX="12" refY="7" orient="auto"><path d="M0 0 L14 7 L0 14z" fill="#087f80"/></marker></defs>')
    out.append('</svg>')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text('\n'.join(out),encoding='utf-8')
    ET.parse(path)


def main():
    proc = subprocess.run([str(ROOT / "scripts" / "aec"), "skill", "list"], cwd=ROOT, text=True, capture_output=True, check=True)
    skills = {item["name"] for item in json.loads(proc.stdout)["skills"]}
    expected = {n for _, group in GROUPS for n in group}
    if skills != expected:
        missing, extra = sorted(skills-expected), sorted(expected-skills)
        print(f"Skill group map needs refresh; ungrouped={missing}; removed={extra}", file=sys.stderr)
        # still render all current skills; ungrouped names are added automatically
    OUT.mkdir(exist_ok=True)
    draw_catalog(skills, OUT/"skills-architecture.svg", OUT/"skills-architecture.png")
    draw_flow(OUT/"skill-request-flow.svg", OUT/"skill-request-flow.png", OUT/"skill-request-flow.gif")
    draw_prompt_flow(OUT/"prompt-execution-flow.svg", OUT/"prompt-execution-flow.png", OUT/"prompt-execution-flow.gif")
    draw_master_architecture(skills, OUT/"aec-master-architecture.png")
    draw_master_architecture_svg(skills, OUT/"aec-master-architecture.svg")
    print(f"Rendered {len(skills)} skills and the AEC master architecture into {OUT}")

if __name__ == "__main__": main()
