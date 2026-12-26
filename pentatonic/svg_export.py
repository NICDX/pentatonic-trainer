# -*- coding: utf-8 -*-
"""Шпаргалка для печати: все 5 позиций лада и весь гриф одной SVG-страницей.

SVG — векторный формат: открывается в любом браузере, печатается без потери
качества. Файл собирается чистым Python, без сторонних библиотек.
"""

from xml.sax.saxutils import escape

from .theory import (SCALES, STRINGS_TOP_TO_BOTTOM, degree_of, frets_in_range, position_window,
                     scale_spelling, scale_title)

COLORS = {
    'page': '#ffffff', 'wood': '#dcc9a3', 'fret': '#5b4a36', 'string': '#2b2b2b',
    'root': '#d9463b', 'note': '#2f6fb0', 'tone': '#8e44ad', 'marker': '#efe2bd',
    'text': '#222222', 'muted': '#666666', 'label': '#ffffff',
}
MARKER_FRETS = (3, 5, 7, 9, 12, 15, 17, 19, 21)
STRING_WIDTHS = (1, 1, 2, 2, 3, 3)
STRING_GAP = 30
DOT_R = 11
PAGE_W = 940
LEFT = 70          # место под названия струн
BLOCK_H = 208      # высота одного блока с заголовком


def _dot_kind(val, root, scale_key):
    if val == root:
        return 'root'
    if (val - root) % 12 in SCALES[scale_key]['color_tones']:
        return 'tone'
    return 'note'


def _diagram(root, scale_key, label_mode, names, fret_start, fret_end, box_start, box_end,
             spacing, y0, heading):
    """SVG-фрагмент одной диаграммы, верхний край — y0."""
    out = []
    out.append('<text x="30" y="%d" font-size="15" font-weight="bold" fill="%s">%s</text>'
               % (y0 + 14, COLORS['text'], escape(heading)))
    top = y0 + 36                       # y первой (тонкой) струны
    bottom = top + 5 * STRING_GAP
    width = LEFT + (fret_end - fret_start) * spacing + 40
    out.append('<rect x="20" y="%d" width="%d" height="%d" rx="8" fill="%s"/>'
               % (top - 20, min(width + 20, PAGE_W - 40), 5 * STRING_GAP + 46, COLORS['wood']))

    for i, (name, _open, _idx, _midi) in enumerate(STRINGS_TOP_TO_BOTTOM):
        y = top + i * STRING_GAP
        out.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="%d"/>'
                   % (LEFT, y, width - 20, y, COLORS['string'], STRING_WIDTHS[i]))
        out.append('<text x="%d" y="%d" font-size="14" font-weight="bold" text-anchor="middle" '
                   'dominant-baseline="central" fill="%s">%s</text>' % (LEFT - 26, y, COLORS['text'], name))

    for f in range(fret_start, fret_end + 1):
        x = LEFT + (f - fret_start) * spacing
        out.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="%d"/>'
                   % (x, top, x, bottom, COLORS['fret'], 5 if f == 0 else 1))
        out.append('<text x="%d" y="%d" font-size="11" text-anchor="middle" fill="%s">%d</text>'
                   % (x, bottom + 17, COLORS['text'], f))

    for f in MARKER_FRETS:
        if fret_start <= f <= fret_end:
            x = LEFT + (f - fret_start) * spacing
            rows = (1.5, 3.5) if f % 12 == 0 else (2.5,)
            for r in rows:
                out.append('<circle class="marker" cx="%d" cy="%.1f" r="5" fill="%s"/>'
                           % (x, top + r * STRING_GAP, COLORS['marker']))

    frets_map = frets_in_range(root, scale_key, box_start, box_end)
    for i, (_name, open_val, idx, _midi) in enumerate(STRINGS_TOP_TO_BOTTOM):
        y = top + i * STRING_GAP
        for f in frets_map[idx]:
            if f < fret_start or f > fret_end:
                continue
            x = LEFT + (f - fret_start) * spacing
            val = (open_val + f) % 12
            kind = _dot_kind(val, root, scale_key)
            label = names[val] if label_mode == 'notes' else (degree_of(val, root, scale_key) or '')
            out.append('<circle class="%s" cx="%d" cy="%d" r="%d" fill="%s" stroke="#222" '
                       'stroke-width="1.2"/>' % (kind, x, y, DOT_R, COLORS[kind]))
            out.append('<text x="%d" y="%d" font-size="10.5" font-weight="bold" text-anchor="middle" '
                       'dominant-baseline="central" fill="%s">%s</text>'
                       % (x, y, COLORS['label'], escape(label)))
    return out


def build_cheatsheet_svg(root, scale_key, label_mode='notes'):
    """Строка с готовым SVG: заголовок, 5 позиций, весь гриф и легенда."""
    scale = SCALES[scale_key]
    names = scale_spelling(root, scale_key)
    title = scale_title(root, scale_key)
    notes = ' – '.join(names[(root + i) % 12] for i in scale['intervals'])
    degrees = ' – '.join(scale['degrees'])

    height = 100 + 6 * BLOCK_H + 56
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
           'font-family="Arial, Helvetica, sans-serif">' % (PAGE_W, height, PAGE_W, height),
           '<rect width="%d" height="%d" fill="%s"/>' % (PAGE_W, height, COLORS['page']),
           '<text x="30" y="42" font-size="26" font-weight="bold" fill="%s">%s — шпаргалка</text>'
           % (COLORS['text'], escape(title[:1].upper() + title[1:])),
           '<text x="30" y="68" font-size="14" fill="%s">Ноты: %s     Ступени: %s</text>'
           % (COLORS['muted'], escape(notes), escape(degrees))]

    y = 90
    for pos in range(1, 6):
        fs, fe = position_window(root, scale_key, pos)
        out += _diagram(root, scale_key, label_mode, names, max(0, fs - 1), fe + 1, fs, fe, 100, y,
                        'Позиция %d  (лады %d–%d)' % (pos, fs, fe))
        y += BLOCK_H
    out += _diagram(root, scale_key, label_mode, names, 0, 15, 0, 15, 54, y,
                    'Весь гриф (лады 0–15)')

    ly = height - 22
    out.append('<circle class="legend" cx="40" cy="%d" r="8" fill="%s"/>' % (ly, COLORS['root']))
    out.append('<text x="56" y="%d" font-size="13" dominant-baseline="central" fill="%s">тоника</text>'
               % (ly, COLORS['text']))
    out.append('<circle class="legend" cx="130" cy="%d" r="8" fill="%s"/>' % (ly, COLORS['note']))
    out.append('<text x="146" y="%d" font-size="13" dominant-baseline="central" fill="%s">нота гаммы</text>'
               % (ly, COLORS['text']))
    if scale['color_tones']:
        out.append('<circle class="legend" cx="270" cy="%d" r="8" fill="%s"/>' % (ly, COLORS['tone']))
        out.append('<text x="286" y="%d" font-size="13" dominant-baseline="central" fill="%s">'
                   '«цветная» нота лада</text>' % (ly, COLORS['text']))
    out.append('<text x="%d" y="%d" font-size="11" text-anchor="end" fill="%s">'
               'Пентатоника — тренажёр для гитары</text>' % (PAGE_W - 30, ly, COLORS['muted']))
    out.append('</svg>')
    return '\n'.join(out)


def save_cheatsheet(path, root, scale_key, label_mode='notes'):
    svg = build_cheatsheet_svg(root, scale_key, label_mode)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(svg)
    return path
