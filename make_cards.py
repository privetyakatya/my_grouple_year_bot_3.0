#!/usr/bin/env python3
"""
make_cards.py — Year-in-Review cards (7 cards, 1200x1500 PNG).

Adapted from scripts/make_cards.py into a function form:

    from make_cards import generate_cards
    paths = generate_cards(stats, output_dir)
    # paths -> list of 7 PNG file paths

Each card is 1200x1500, dark theme matching GroupLe/MintManga.

Number formatting
-----------------
fmt() uses the FIGURE SPACE (U+2007) as a thousands separator. Liberation
Mono does NOT support the thin space U+2009 (matplotlib warns), so do not
switch to it.
"""

import io
import json
import os
import textwrap

import numpy as np
import matplotlib
matplotlib.use('Agg')            # headless
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import FancyBboxPatch, Circle, Wedge, Rectangle
from matplotlib.image import imread
from PIL import Image

# ---------- Fonts (guarded — work both locally and in Docker) ----------
_FONT_PATHS = [
    '/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf',
    '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
    '/usr/share/fonts/truetype/liberation/LiberationSans-Italic.ttf',
    '/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
]
for _p in _FONT_PATHS:
    if os.path.exists(_p):
        try:
            fm.fontManager.addfont(_p)
        except Exception:
            pass
plt.rcParams['font.sans-serif'] = ['Liberation Sans', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

# ---------- Palette ----------
BG     = "#222222"
BG2    = "#212122"
CARD   = "#2f2f2f"
CARD2  = "#3b3b3b"
ACCENT = "#375a7f"
LINK   = "#5080b3"
TEXT   = "#e1e1e1"
MUTED  = "#9ba4a8"

C_READING  = "#FFA502"
C_WATCHING = "#54A0FF"
C_DONE     = "#5FCF80"
C_PLAN     = "#A55EEA"
C_FAV      = "#FFD050"
C_HOLD     = "#90A1B9"
C_DROP     = "#FF2323"

R_HI   = "#5FCF80"
R_MID  = "#FFD050"
R_LOW  = "#FFA502"
R_BAD  = "#FF2323"

W, H = 1200, 1500


def fmt(n):
    """4156 -> '4\\u2007416' (figure space — supported by Liberation Mono)."""
    return f"{n:,}".replace(',', '\u2007')


# ---------- avatar cache (per generate_cards call) ----------
class _Ctx:
    stats = None
    avatar = None      # PIL.Image or None


def _load_avatar():
    p = _Ctx.stats['card1_cover'].get('avatar_path')
    if p and os.path.exists(p):
        try:
            return Image.open(p).convert('RGB')
        except Exception:
            pass
    return None


def draw_avatar(ax, cx, cy, r):
    """Square avatar with a colored border frame (no circle crop)."""
    s = r * 2  # square side
    if _Ctx.avatar is not None:
        buf = io.BytesIO()
        _Ctx.avatar.resize((s, s), Image.LANCZOS).save(buf, format='PNG')
        buf.seek(0)
        im = imread(buf)
        ax.imshow(im, extent=(cx - r, cx + r, cy - r, cy + r),
                  zorder=6, origin='upper')
        ax.add_patch(Rectangle((cx - r - 4, cy - r - 4), s + 8, s + 8,
                     fill=False, edgecolor=LINK, linewidth=3, zorder=7))
    else:
        ax.add_patch(Rectangle((cx - r, cy - r), s, s, facecolor=CARD2,
                     edgecolor=LINK, linewidth=3, zorder=6))
        uname = _Ctx.stats['card1_cover'].get('username', '?')
        initials = ''.join([c for c in uname.upper() if c.isalpha()][:2]) or '?'
        ax.text(cx, cy, initials, fontsize=r * 0.9, color=LINK,
                fontweight='bold', ha='center', va='center',
                family='Liberation Sans', zorder=7)


def canvas():
    fig = plt.figure(figsize=(12, 15), dpi=100, facecolor=BG)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis('off')
    return fig, ax


def txt(ax, x, y, s, size=24, color=TEXT, weight='normal', ha='left', va='center',
        style='normal', family='Liberation Sans'):
    return ax.text(x, y, s, fontsize=size, color=color, fontweight=weight,
                   ha=ha, va=va, fontstyle=style, family=family)


def bg_glow(ax):
    for r, a in [(480, 0.05), (320, 0.03)]:
        ax.add_patch(Circle((W - 80, H - 100), r, color=ACCENT, alpha=a, zorder=0))
    for r, a in [(420, 0.04)]:
        ax.add_patch(Circle((100, 80), r, color=LINK, alpha=a, zorder=0))


def card_badge(ax, n, total=7):
    ax.add_patch(Circle((W - 60, H - 60), 32, color=CARD2, zorder=5))
    txt(ax, W - 60, H - 60, f"{n}/{total}", size=20, color=MUTED,
        weight='bold', ha='center')


def footer(ax):
    uname = _Ctx.stats['card1_cover'].get('username', 'user')
    label = _Ctx.stats['period'].get('label', 'Итоги года')
    txt(ax, W / 2, 40,
        f"{uname} · MintManga + GroupLe · {label.lower()}",
        size=16, color=MUTED, ha='center')


def section_label(ax, x, y, s, color=LINK):
    txt(ax, x, y, s.upper(), size=20, color=color, weight='bold')


def donut(ax, cx, cy, r_out, r_in, segments, colors, edge=BG):
    total = sum(v for _, v in segments) or 1
    angle = 90.0
    for (label, value), color in zip(segments, colors):
        sweep = 360.0 * value / total
        ax.add_patch(Wedge((cx, cy), r_out, angle - sweep, angle,
                           width=r_out - r_in, facecolor=color,
                           edgecolor=edge, linewidth=2, zorder=3))
        angle -= sweep


# ============================================================
# CARD 1 — COVER
# ============================================================
def card1(out_dir):
    fig, ax = canvas()
    bg_glow(ax)
    c1 = _Ctx.stats['card1_cover']
    label = _Ctx.stats['period'].get('label', 'Итоги года')
    # period label header uses the year-ish text from stats
    section_label(ax, 80, H - 80, f"Итоги года · {label.replace('Итоги ', '')}")
    txt(ax, 80, H - 180, "Мой год", size=92, color=TEXT, weight='bold')
    txt(ax, 80, H - 280, "в манге", size=92, color=LINK, weight='bold')
    txt(ax, 80, H - 350, f"@{c1['username']}", size=32, color=MUTED)
    draw_avatar(ax, W - 140, H - 140, 80)

    m = c1['metrics']
    tiles = [
        (fmt(m['bookmarks']), "в закладках", LINK),
        (fmt(m['comments']), "комментариев", C_FAV),
        (str(m['thanks']), "благодарностей", C_DONE),
        (str(m['medals']), "медали", C_PLAN),
    ]
    tx, ty = 80, H / 2 - 50
    tile_w, tile_h = 520, 200
    for i, (num, label, col) in enumerate(tiles):
        col_i = i % 2
        row_i = i // 2
        x = tx + col_i * (tile_w + 40)
        y = ty - row_i * (tile_h + 30)
        ax.add_patch(FancyBboxPatch((x, y - tile_h / 2), tile_w, tile_h,
                     boxstyle="round,pad=0.02", linewidth=0,
                     facecolor=CARD, zorder=2))
        txt(ax, x + tile_w / 2, y + 30, num, size=52, color=col,
            weight='bold', ha='center', family='Liberation Mono')
        txt(ax, x + tile_w / 2, y - 50, label, size=22, color=MUTED,
            ha='center')

    txt(ax, W / 2, 160, c1['period_range'], size=24, color=MUTED, ha='center')
    card_badge(ax, 1)
    footer(ax)
    path = os.path.join(out_dir, "card_01_cover.png")
    fig.savefig(path, dpi=100, facecolor=BG)
    plt.close(fig)
    return path


# ============================================================
# CARD 2 — LIBRARY
# ============================================================
def card2(out_dir):
    fig, ax = canvas()
    bg_glow(ax)
    c2 = _Ctx.stats['card2_library']
    section_label(ax, 80, H - 80, "Библиотека")
    txt(ax, 80, H - 170, "Что в закладках", size=56, color=TEXT, weight='bold')

    txt(ax, W - 80, H - 170, "работ всего", size=22, color=MUTED,
        ha='right', va='center')
    txt(ax, W - 80, H - 110, f"{c2['total']}", size=52, color=LINK,
        weight='bold', ha='right', family='Liberation Mono')

    # Layout: donut on the LEFT, legend on the RIGHT, two stacked blocks,
    # then a bottom row with two stat cards.
    DONUT_X = 300
    DONUT_R = 95
    DONUT_R_IN = 62
    LEGEND_X = 560
    LEGEND_VAL_X = W - 80
    row_step = 50

    # ---- Block 1: by type ----
    block1_y = 1120
    txt(ax, 80, 1280, "По типам", size=28, color=LINK, weight='bold')
    types = c2['by_type']
    main_types = [(k, v) for k, v in types.items() if k and v >= 5]
    other = sum(v for k, v in types.items() if not k or v < 5)
    if other:
        main_types.append(("Другое", other))
    type_colors = [LINK, ACCENT, C_DONE, MUTED][:len(main_types)] \
        if main_types else [MUTED]
    if main_types:
        donut(ax, DONUT_X, block1_y, DONUT_R, DONUT_R_IN, main_types, type_colors)
    n1 = len(main_types)
    leg_top = block1_y + (n1 - 1) * row_step / 2 if n1 else block1_y
    for i, ((l, v), c) in enumerate(zip(main_types, type_colors)):
        ly = leg_top - i * row_step
        ax.add_patch(Circle((LEGEND_X + 10, ly), 10, color=c, zorder=4))
        txt(ax, LEGEND_X + 32, ly, l, size=22, color=TEXT, va='center')
        txt(ax, LEGEND_VAL_X, ly, f"{v}", size=22, color=c, weight='bold',
            ha='right', va='center', family='Liberation Mono')

    # ---- Block 2: by rating ----
    block2_y = 720
    txt(ax, 80, 880, "По оценкам", size=28, color=LINK, weight='bold')
    rb = c2['by_rating']
    rating_segs = [("4.5–5", rb.get('4.5-5', 0)),
                   ("3.5–4", rb.get('3.5-4', 0)),
                   ("2.5–3", rb.get('2.5-3', 0)),
                   ("1–2",   rb.get('1-2', 0))]
    rating_colors = [R_HI, R_MID, R_LOW, R_BAD]
    if any(v for _, v in rating_segs):
        donut(ax, DONUT_X, block2_y, DONUT_R, DONUT_R_IN, rating_segs, rating_colors)
    n2 = len(rating_segs)
    leg_top2 = block2_y + (n2 - 1) * row_step / 2
    for i, ((l, v), c) in enumerate(zip(rating_segs, rating_colors)):
        ly = leg_top2 - i * row_step
        ax.add_patch(Circle((LEGEND_X + 10, ly), 10, color=c, zorder=4))
        txt(ax, LEGEND_X + 32, ly, l, size=22, color=TEXT, va='center')
        txt(ax, LEGEND_VAL_X, ly, f"{v}", size=22, color=c, weight='bold',
            ha='right', va='center', family='Liberation Mono')

    # ---- Bottom row ----
    sf = c2['start_finish']
    wr = c2['waiting_rating']
    row_y = 230
    row_h = 150
    ax.add_patch(FancyBboxPatch((80, row_y - row_h // 2), 520, row_h,
                 boxstyle="round,pad=0.02", linewidth=0,
                 facecolor=CARD2, zorder=2))
    txt(ax, 340, row_y + 30, f"{wr}", size=44, color=C_FAV, weight='bold',
        ha='center', family='Liberation Mono')
    txt(ax, 340, row_y - 30, "ждут твоей оценки", size=20, color=MUTED,
        ha='center')

    ax.add_patch(FancyBboxPatch((640, row_y - row_h // 2), 480, row_h,
                 boxstyle="round,pad=0.02", linewidth=0,
                 facecolor=CARD2, zorder=2))
    txt(ax, 880, row_y + 30, f"{sf['started']}", size=44, color=C_READING,
        weight='bold', ha='center', family='Liberation Mono')
    txt(ax, 880, row_y - 30, "в активном чтении", size=20, color=MUTED,
        ha='center')
    if sf['no_status']:
        txt(ax, 880, row_y - 55, f"({sf['no_status']} без статуса)",
            size=14, color=MUTED, ha='center', style='italic')

    card_badge(ax, 2)
    footer(ax)
    path = os.path.join(out_dir, "card_02_library.png")
    fig.savefig(path, dpi=100, facecolor=BG)
    plt.close(fig)
    return path


# ============================================================
# CARD 3 — GENRES & AUTHORS
# ============================================================
def card3(out_dir):
    fig, ax = canvas()
    bg_glow(ax)
    c3 = _Ctx.stats['card3_genres']
    section_label(ax, 80, H - 80, "Что читаешь")
    txt(ax, 80, H - 170, "Жанры и авторы", size=50, color=TEXT, weight='bold')

    txt(ax, 80, H - 260, "Любимые жанры", size=26, color=LINK, weight='bold')
    top_g = c3['top_genres'][:10]
    max_g = top_g[0][1] if top_g else 1
    y = H - 340
    colors_g = [C_FAV, LINK, C_DONE, C_PLAN, C_READING, C_WATCHING,
                C_HOLD, MUTED, "#7FB3D5", "#A3E4D7"]
    row_h = 44
    BAR_X = 480          # moved right so long names fit
    BAR_W = 480          # narrower bar
    for i, (name, cnt) in enumerate(top_g):
        col = colors_g[i % len(colors_g)]
        disp = name if len(name) <= 30 else name[:29] + "…"
        txt(ax, 80, y, disp, size=22, color=TEXT, va='center')
        bar_w = (cnt / max_g) * BAR_W
        ax.add_patch(FancyBboxPatch((BAR_X, y - 12), BAR_W, 24,
                     boxstyle="round,pad=0.02", linewidth=0,
                     facecolor=BG2, zorder=2))
        ax.add_patch(FancyBboxPatch((BAR_X, y - 12), bar_w, 24,
                     boxstyle="round,pad=0.02", linewidth=0,
                     facecolor=col, alpha=0.85, zorder=3))
        txt(ax, W - 80, y, f"{cnt}", size=22, color=col, weight='bold',
            ha='right', va='center', family='Liberation Mono')
        y -= row_h

    txt(ax, 80, y - 30, "Чаще других встречались", size=26, color=LINK,
        weight='bold')
    y -= 100
    for i, (name, cnt) in enumerate(c3['top_authors'][:5]):
        txt(ax, 80, y, f"{i + 1}.", size=22, color=MUTED, weight='bold',
            va='center', family='Liberation Mono')
        author = name if len(name) <= 30 else name[:28] + "…"
        txt(ax, 140, y, author, size=22, color=TEXT, va='center')
        txt(ax, W - 80, y, f"{cnt}×", size=22, color=C_PLAN, weight='bold',
            ha='right', va='center', family='Liberation Mono')
        y -= 48

    card_badge(ax, 3)
    footer(ax)
    path = os.path.join(out_dir, "card_03_genres.png")
    fig.savefig(path, dpi=100, facecolor=BG)
    plt.close(fig)
    return path


# ============================================================
# CARD 4 — TOP-10 FAVORITES
# ============================================================
def card4(out_dir):
    fig, ax = canvas()
    bg_glow(ax)
    section_label(ax, 80, H - 80, "Любимое")
    txt(ax, 80, H - 170, "Топ-10 любимых", size=56, color=TEXT, weight='bold')

    top = _Ctx.stats['card4_favorites']['top10']
    medal_colors = [C_FAV, "#C0C0C0", "#CD7F32"] + [MUTED] * 7
    y = H - 290
    row_h = 115
    for i, w in enumerate(top):
        ax.add_patch(Circle((110, y), 30, color=CARD2, zorder=2))
        txt(ax, 110, y, str(i + 1), size=26, color=medal_colors[i],
            weight='bold', ha='center', family='Liberation Mono')
        title = w['title']
        if len(title) > 42:
            title = title[:40] + "…"
        txt(ax, 165, y + 6, title, size=24, color=TEXT, weight='bold',
            va='center')
        star_part = f"★ {w['rating']:.1f}"
        rest_part = f"  ·  {w['comments']} комментариев"
        txt(ax, 165, y - 28, star_part, size=17, color=MUTED, va='center',
            family='DejaVu Sans')
        txt(ax, 165 + 70, y - 28, rest_part, size=17, color=MUTED,
            va='center', family='Liberation Sans')
        ax.plot([80, W - 80], [y - 50, y - 50], color=BG2, linewidth=1.5,
                zorder=1)
        y -= row_h

    card_badge(ax, 4)
    footer(ax)
    path = os.path.join(out_dir, "card_04_favorites.png")
    fig.savefig(path, dpi=100, facecolor=BG)
    plt.close(fig)
    return path


# ============================================================
# CARD 5 — CHAPTERS READ
# ============================================================
def card5(out_dir):
    fig, ax = canvas()
    bg_glow(ax)
    c5 = _Ctx.stats['card5_chapters']
    section_label(ax, 80, H - 80, "Сколько прочитано")
    txt(ax, 80, H - 170, "Глав за год", size=56, color=TEXT, weight='bold')

    txt(ax, W / 2, H - 330, fmt(c5['total_chapters']), size=110,
        color=C_READING, weight='bold', ha='center', family='Liberation Mono')
    txt(ax, W / 2, H - 410, "глав прочитано", size=28, color=MUTED,
        ha='center')

    txt(ax, 80, H - 520, "По вкладкам", size=26, color=LINK, weight='bold')
    bs = c5['by_status']
    done_n = bs.get('Готово', 0)
    ax.add_patch(FancyBboxPatch((80, H - 680), 520, 130,
                 boxstyle="round,pad=0.02", linewidth=0,
                 facecolor=CARD, zorder=2))
    txt(ax, 340, H - 590, fmt(done_n), size=42, color=C_DONE, weight='bold',
        ha='center', family='Liberation Mono')
    txt(ax, 340, H - 650, "глав в «Готово»", size=20, color=MUTED, ha='center')

    prog_n = bs.get('В процессе', 0)
    ax.add_patch(FancyBboxPatch((640, H - 680), 480, 130,
                 boxstyle="round,pad=0.02", linewidth=0,
                 facecolor=CARD, zorder=2))
    txt(ax, 880, H - 590, fmt(prog_n), size=42, color=C_READING,
        weight='bold', ha='center', family='Liberation Mono')
    txt(ax, 880, H - 650, "глав в «В процессе»", size=20, color=MUTED,
        ha='center')

    txt(ax, W / 2, H - 740,
        f"{c5['works_fully_read']} работ дочитано  ·  "
        f"{c5['works_in_progress']} в процессе",
        size=22, color=TEXT, ha='center')

    txt(ax, 80, H - 820, "Самые длинные прочитанные", size=26, color=LINK,
        weight='bold')
    top_long = c5.get('top10_longest', c5.get('top3_longest', []))
    y = H - 900
    for i, w in enumerate(top_long[:10]):
        txt(ax, 80, y, f"{i + 1}.", size=20, color=MUTED, weight='bold',
            va='center', family='Liberation Mono')
        title = w['title'] if len(w['title']) <= 34 else w['title'][:32] + "…"
        txt(ax, 130, y, title, size=21, color=TEXT, va='center')
        txt(ax, W - 80, y, f"{fmt(w['chapters'])} глав", size=20,
            color=C_READING, weight='bold', ha='right', va='center',
            family='Liberation Mono')
        y -= 55

    card_badge(ax, 5)
    footer(ax)
    path = os.path.join(out_dir, "card_05_chapters.png")
    fig.savefig(path, dpi=100, facecolor=BG)
    plt.close(fig)
    return path


# ============================================================
# CARD 6 — COMMUNICATION
# ============================================================
def card6(out_dir):
    fig, ax = canvas()
    bg_glow(ax)
    c6 = _Ctx.stats['card6_communication']
    section_label(ax, 80, H - 80, "Общение")
    txt(ax, 80, H - 170, "Комментарии и благодарности", size=42,
        color=TEXT, weight='bold')

    txt(ax, W / 2, H - 290, fmt(c6['total_comments']), size=72, color=LINK,
        weight='bold', ha='center', family='Liberation Mono')
    txt(ax, W / 2, H - 380,
        f"комментариев под {c6['unique_works_commented']} работами",
        size=24, color=MUTED, ha='center')

    txt(ax, 80, H - 470, "По месяцам", size=26, color=LINK, weight='bold')
    months = c6['by_month']
    month_names = {'01': 'янв', '02': 'фев', '03': 'мар', '04': 'апр',
                   '05': 'май', '06': 'июн', '07': 'июл', '08': 'авг',
                   '09': 'сен', '10': 'окт', '11': 'ноя', '12': 'дек'}
    ms = [m['month'] for m in months]
    vals = [m['count'] for m in months]
    maxv = max(vals) if vals else 1
    bar_w = 70
    gap = 22
    chart_h = 200
    chart_y = H - 870
    total_w = len(ms) * bar_w + (len(ms) - 1) * gap if ms else 0
    start_x = (W - total_w) / 2
    for i, (m, v) in enumerate(zip(ms, vals)):
        x = start_x + i * (bar_w + gap)
        h = (v / maxv) * chart_h
        is_peak = (v == maxv)
        ax.add_patch(FancyBboxPatch((x, chart_y), bar_w, h,
                     boxstyle="round,pad=0.02", linewidth=0,
                     facecolor=C_FAV if is_peak else LINK,
                     alpha=0.95 if is_peak else 0.55, zorder=3))
        txt(ax, x + bar_w / 2, chart_y + h + 18, fmt(v),
            size=14 if is_peak else 12,
            color=C_FAV if is_peak else MUTED,
            weight='bold' if is_peak else 'normal',
            ha='center', family='Liberation Mono')
        txt(ax, x + bar_w / 2, chart_y - 22,
            month_names.get(m[5:7], m), size=14,
            color=C_FAV if is_peak else MUTED,
            weight='bold' if is_peak else 'normal', ha='center')
    peak = c6['peak_month']
    txt(ax, W / 2, chart_y - 50, f"пик — {peak['label']} ({fmt(peak['count'])})",
        size=18, color=MUTED, ha='center', style='italic')

    txt(ax, 80, H - 970, "Где активнее всего", size=26, color=LINK,
        weight='bold')
    y = H - 1040
    for i, w in enumerate(c6['top5_works_comments']):
        txt(ax, 80, y, f"{i + 1}.", size=20, color=MUTED, weight='bold',
            va='center', family='Liberation Mono')
        title = w['title'] if len(w['title']) <= 28 else w['title'][:26] + "…"
        txt(ax, 130, y, title, size=20, color=TEXT, va='center')
        txt(ax, W - 80, y, fmt(w['count']), size=20, color=LINK,
            weight='bold', ha='right', va='center', family='Liberation Mono')
        y -= 42

    # ---- two boxes at the bottom: thanks (left) + longest comment (right) ----
    box_w = 480
    box_h = 170          # увеличили, чтобы работа+глава поместились отдельной строкой
    box_y = 70
    box_gap = 40
    left_x = (W - (2 * box_w + box_gap)) / 2      # thanks box
    right_x = left_x + box_w + box_gap            # longest-comment box

    # LEFT: thanks to translators
    ax.add_patch(FancyBboxPatch((left_x, box_y), box_w, box_h,
                 boxstyle="round,pad=0.02", linewidth=0,
                 facecolor=CARD2, zorder=2))
    txt(ax, left_x + box_w / 2, box_y + 105,
        f"{c6['total_thanks']}", size=44, color=C_DONE,
        weight='bold', ha='center', family='Liberation Mono')
    txt(ax, left_x + box_w / 2, box_y + 50,
        f"благодарностей · {c6['thanks_percent']}%",
        size=16, color=MUTED, ha='center')

    # RIGHT: longest comment (char count + work/chap)
    lc = c6.get('longest_comment')
    ax.add_patch(FancyBboxPatch((right_x, box_y), box_w, box_h,
                 boxstyle="round,pad=0.02", linewidth=0,
                 facecolor=CARD, zorder=2))
    if lc:
        # верхняя строка — число символов
        txt(ax, right_x + box_w / 2, box_y + 115,
            fmt(lc['chars']), size=40, color=C_FAV,
            weight='bold', ha='center', family='Liberation Mono')
        txt(ax, right_x + box_w / 2, box_y + 72,
            "символов", size=15, color=MUTED, ha='center')
        # нижняя строка — работа и глава (полностью, переносится если длинное)
        work = lc['work'] or '—'
        chap = lc.get('chap')
        if chap and str(chap) != '0':
            sub = f"{work} · гл. {chap}"
        else:
            sub = work
        # если слишком длинно — обрезаем
        if len(sub) > 38:
            sub = sub[:36] + '…'
        txt(ax, right_x + box_w / 2, box_y + 28, sub,
            size=15, color=TEXT, ha='center')
    else:
        txt(ax, right_x + box_w / 2, box_y + box_h / 2,
            "нет данных", size=18, color=MUTED, ha='center')

    card_badge(ax, 6)
    footer(ax)
    path = os.path.join(out_dir, "card_06_communication.png")
    fig.savefig(path, dpi=100, facecolor=BG)
    plt.close(fig)
    return path


# ============================================================
# CARD 7 — PROFILE & WRAP
# ============================================================
def card7(out_dir):
    fig, ax = canvas()
    bg_glow(ax)
    c7 = _Ctx.stats['card7_profile']
    section_label(ax, 80, H - 80, "Итог")
    txt(ax, 80, H - 180, "Картина года", size=72, color=TEXT, weight='bold')
    txt(ax, 80, H - 250, "твой год в цифрах", size=28, color=MUTED,
        style='italic')
    draw_avatar(ax, W - 140, H - 140, 80)

    persona = c7['persona']
    wrapped = textwrap.wrap(persona, width=60)
    y = H - 340
    for line in wrapped:
        txt(ax, 80, y, line, size=23, color=TEXT)
        y -= 36

    p = c7['profile']
    txt(ax, 80, y - 50, "Профиль", size=24, color=LINK, weight='bold')
    y -= 100
    facts = [
        f"Ранг: {p.get('rank') or '—'}",
        f"Регистрация: {p.get('registered') or '—'}",
        f"Отзывов: {c7['reviews_count']}   ·   Сообщений на форуме: "
        f"{c7['messages_count']}",
        f"Медалей за год: {c7['medals_in_period']}",
    ]
    for f in facts:
        txt(ax, 100, y, f, size=21, color=TEXT)
        y -= 34

    txt(ax, 80, y - 40, "Больше всего упоминаний", size=26, color=LINK,
        weight='bold')
    y -= 90
    txt(ax, 80, y, "с кем чаще всего общались в комментариях", size=17,
        color=MUTED, style='italic')
    y -= 50
    fcolors = [C_FAV, "#C0C0C0", "#CD7F32", MUTED, MUTED]
    for i, fr in enumerate(c7['friends']):
        col = fcolors[i] if i < len(fcolors) else MUTED
        txt(ax, 100, y, f"{i + 1}.", size=22, color=MUTED, weight='bold',
            va='center', family='Liberation Mono')
        txt(ax, 150, y, f"@{fr['nick']}", size=24, color=col, weight='bold',
            va='center')
        txt(ax, W - 80, y, fmt(fr['count']), size=22, color=MUTED,
            weight='bold', ha='right', va='center', family='Liberation Mono')
        y -= 46

    ax.add_patch(FancyBboxPatch((80, 70), W - 160, 80,
                 boxstyle="round,pad=0.02", linewidth=0,
                 facecolor=CARD, zorder=2))
    txt(ax, W / 2, 110, "Спасибо, что делаешь сообщество живым",
        size=22, color=LINK, ha='center', weight='bold')

    card_badge(ax, 7)
    footer(ax)
    path = os.path.join(out_dir, "card_07_profile.png")
    fig.savefig(path, dpi=100, facecolor=BG)
    plt.close(fig)
    return path


# ============================================================
# PUBLIC ENTRY POINT
# ============================================================
def generate_cards(stats, output_dir):
    """Generate all 7 cards from a stats dict; return list of PNG paths.

    Parameters
    ----------
    stats : dict
        Output of compute_stats.compute_stats(...).
    output_dir : str
        Directory to write card_01_cover.png ... card_07_profile.png into.
        Created if it does not exist.

    Returns
    -------
    list[str] — 7 PNG file paths (cover, library, genres, favorites,
                chapters, communication, profile), in that order.
    """
    os.makedirs(output_dir, exist_ok=True)
    _Ctx.stats = stats
    _Ctx.avatar = _load_avatar()
    try:
        paths = [
            card1(output_dir),
            card2(output_dir),
            card3(output_dir),
            card4(output_dir),
            card5(output_dir),
            card6(output_dir),
            card7(output_dir),
        ]
    finally:
        # free memory between requests
        _Ctx.stats = None
        _Ctx.avatar = None
        plt.close('all')
    return paths


# ============================================================
# CLI — render from stats.json
# ============================================================
if __name__ == '__main__':
    import sys
    stats_path = sys.argv[1] if len(sys.argv) > 1 \
        else '/home/z/my-project/download/stats.json'
    out_dir = sys.argv[2] if len(sys.argv) > 2 \
        else '/home/z/my-project/download'
    with open(stats_path, encoding='utf-8') as f:
        stats = json.load(f)
    paths = generate_cards(stats, out_dir)
    print(f"Generated {len(paths)} cards in {out_dir}:")
    for p in paths:
        print(f"  {os.path.basename(p)}  ({os.path.getsize(p):,} bytes)")
