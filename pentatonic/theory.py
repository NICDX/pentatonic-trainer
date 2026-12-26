# -*- coding: utf-8 -*-
"""Музыкальная теория для приложения «Пентатоника».

Здесь нет ничего, что зависит от tkinter или звука: ноты, лады, позиции на
грифе, разбор аккордов, определение тональности и анализ прогрессии.
Благодаря этому всё покрывается обычными unit-тестами.
"""

import re

# =============================================================================
# Ноты и их написание (диезы / бемоли)
# =============================================================================

NOTE_NAMES_SHARP = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
NOTE_NAMES_FLAT = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B']
NOTE_NAMES = NOTE_NAMES_SHARP  # обратная совместимость

# Варианты тоники для выпадающего списка: индекс == значение ноты (0..11)
ROOT_CHOICES = ['C', 'C#/Db', 'D', 'D#/Eb', 'E', 'F', 'F#/Gb', 'G', 'G#/Ab', 'A', 'A#/Bb', 'B']

# Мажорные тональности, которые пишутся бемолями: F, Bb, Eb, Ab, Db
FLAT_MAJOR_TONICS = {5, 10, 3, 8, 1}


def note_name(value, flats=False):
    return (NOTE_NAMES_FLAT if flats else NOTE_NAMES_SHARP)[value % 12]


def note_value(letter, accidental=''):
    base = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}[letter]
    if accidental == '#':
        base += 1
    elif accidental == 'b':
        base -= 1
    return base % 12


# =============================================================================
# Гитара
# =============================================================================

# Открытая 6-я струна (E). От неё отсчитываются лады для позиций-«коробок».
STRING_LOW_E = 4

# Порядок отображения: сверху вниз — от 1-й (тонкой) до 6-й (толстой) струны.
# (подпись, нота открытой струны 0..11, номер струны 1..6, MIDI открытой струны)
STRINGS_TOP_TO_BOTTOM = [
    ('e', 4, 1, 64),   # E4
    ('B', 11, 2, 59),  # B3
    ('G', 7, 3, 55),   # G3
    ('D', 2, 4, 50),   # D3
    ('A', 9, 5, 45),   # A2
    ('E', 4, 6, 40),   # E2
]
STRING_MIDI_LOW_TO_HIGH = [40, 45, 50, 55, 59, 64]

# =============================================================================
# Лады
# =============================================================================

SCALES = {
    'minor_pentatonic': {
        'label': 'Минорная пентатоника',
        'short': 'минорная пентатоника',
        'intervals': [0, 3, 5, 7, 10],
        'degrees': ['1', 'b3', '4', '5', 'b7'],
        'color_tones': [],
        'tip': 'Универсальная гамма рока и блюза: звучит над минорными аккордами '
               'и (с блюзовым оттенком) над доминантовыми.',
    },
    'major_pentatonic': {
        'label': 'Мажорная пентатоника',
        'short': 'мажорная пентатоника',
        'intervals': [0, 2, 4, 7, 9],
        'degrees': ['1', '2', '3', '5', '6'],
        'color_tones': [],
        'tip': 'Светлое «кантри/поп» звучание для мажорных аккордов. Ноты те же, '
               'что у параллельной минорной пентатоники.',
    },
    'natural_minor': {
        'label': 'Натуральный минор (эолийский)',
        'short': 'натуральный минор',
        'intervals': [0, 2, 3, 5, 7, 8, 10],
        'degrees': ['1', '2', 'b3', '4', '5', 'b6', 'b7'],
        'color_tones': [2, 8],
        'tip': 'Пентатоника + 2 и b6 (фиолетовые): полный минор, мрачнее и «кинематографичнее».',
    },
    'dorian': {
        'label': 'Дорийский лад',
        'short': 'дорийский лад',
        'intervals': [0, 2, 3, 5, 7, 9, 10],
        'degrees': ['1', '2', 'b3', '4', '5', '6', 'b7'],
        'color_tones': [2, 9],
        'tip': 'Минор со светлой 6-й ступенью (Santana, Pink Floyd): хорош над минорным '
               'аккордом с мажорным IV, например Am–D.',
    },
    'mixolydian': {
        'label': 'Миксолидийский лад',
        'short': 'миксолидийский лад',
        'intervals': [0, 2, 4, 5, 7, 9, 10],
        'degrees': ['1', '2', '3', '4', '5', '6', 'b7'],
        'color_tones': [5, 10],
        'tip': 'Мажор с b7: рок и блюз над доминантовыми аккордами и ходами вроде D–C–G.',
    },
    'blues': {
        'label': 'Блюзовая гамма (мин. пент. + b5)',
        'short': 'блюзовая гамма',
        'intervals': [0, 3, 5, 6, 7, 10],
        'degrees': ['1', 'b3', '4', 'b5', '5', 'b7'],
        'color_tones': [6],
        'tip': 'Минорная пентатоника + блю-нота b5 (фиолетовая): она проходящая, '
               'на ней не задерживаются.',
    },
}

# Лады, содержащие минорную пентатонику как подмножество: коробка привязана к тонике.
MINOR_FAMILY = {'minor_pentatonic', 'blues', 'natural_minor', 'dorian'}
# Лады, содержащие мажорную пентатонику: коробка привязана к тонике ОТНОСИТЕЛЬНОГО
# минора (root - 3 полутона) — формы идентичны.
MAJOR_FAMILY = {'major_pentatonic', 'mixolydian'}

# Смещения (в ладах) начала «коробок»-позиций 1..5 относительно лада тоники на 6-й
# струне. Проверено вычислением нот по всему грифу для A minor pentatonic:
# позиции 5-8, 7-10, 9-12, 12-15, 2-5.
POSITION_OFFSETS = [0, 2, 4, 7, -3]

# Ширина окна позиции подобрана вычислением: на струне попадает 2-3 ноты
# (классическая система «3 ноты на струну» для 7-ступенных ладов).
POSITION_WIDTH = {
    'minor_pentatonic': 3,
    'major_pentatonic': 3,
    'blues': 4,
    'natural_minor': 4,
    'dorian': 4,
    'mixolydian': 4,
}

POSITION_LABELS = ['Позиция 1', 'Позиция 2', 'Позиция 3', 'Позиция 4', 'Позиция 5', 'Весь гриф']


def scale_note_set(root, scale_key):
    return set((root + i) % 12 for i in SCALES[scale_key]['intervals'])


def degree_of(value, root, scale_key):
    intervals = SCALES[scale_key]['intervals']
    diff = (value - root) % 12
    if diff in intervals:
        return SCALES[scale_key]['degrees'][intervals.index(diff)]
    return None


def anchor_root_for(root, scale_key):
    if scale_key in MAJOR_FAMILY:
        return (root - 3) % 12
    return root


def position_window(root, scale_key, position_index):
    """(fret_start, fret_end) для позиции 1..5 (движимая форма)."""
    anchor_fret = (anchor_root_for(root, scale_key) - STRING_LOW_E) % 12
    base = anchor_fret + POSITION_OFFSETS[position_index - 1]
    if base < 0:
        base += 12
    return base, base + POSITION_WIDTH.get(scale_key, 3)


def frets_in_range(root, scale_key, fret_start, fret_end):
    """Для каждой струны (1..6) — лады диапазона, входящие в гамму."""
    notes = scale_note_set(root, scale_key)
    result = {}
    for _name, open_val, idx, _midi in STRINGS_TOP_TO_BOTTOM:
        result[idx] = [f for f in range(max(0, fret_start), fret_end + 1)
                       if (open_val + f) % 12 in notes]
    return result


# =============================================================================
# Правописание нот: диезы или бемоли
# =============================================================================

def uses_flats(root, scale_key):
    """Писать ли ноты лада бемолями (по тональности родительского мажора)."""
    if scale_key == 'mixolydian':
        parent = (root + 5) % 12
    elif scale_key == 'dorian':
        parent = (root + 10) % 12
    elif scale_key in MAJOR_FAMILY:
        parent = root
    else:  # минорная семья: относительный мажор на малую терцию выше
        parent = (root + 3) % 12
    return parent in FLAT_MAJOR_TONICS


def scale_spelling(root, scale_key):
    """{значение ноты: правильное название} для нот лада."""
    flats = uses_flats(root, scale_key)
    names = {}
    for iv in SCALES[scale_key]['intervals']:
        v = (root + iv) % 12
        # блю-нота b5 по традиции пишется бемолем (Eb в A блюзе, Bb в E блюзе)
        use_flat = True if (scale_key == 'blues' and iv == 6) else flats
        names[v] = note_name(v, use_flat)
    return names


def key_uses_flats(tonic, minor=False):
    major_tonic = (tonic + 3) % 12 if minor else tonic
    return major_tonic in FLAT_MAJOR_TONICS


def key_name(tonic, minor=False):
    return note_name(tonic, key_uses_flats(tonic, minor))


def scale_title(root, scale_key):
    """Например: «F мажорная пентатоника»."""
    return '%s %s' % (note_name(root, uses_flats(root, scale_key)), SCALES[scale_key]['short'])


# =============================================================================
# Паттерны для разминки
# =============================================================================

PATTERNS = [
    ('updown', 'Вверх-вниз'),
    ('up', 'Вверх'),
    ('down', 'Вниз'),
    ('triplets_up', 'По три вверх (1-2-3, 2-3-4…)'),
    ('triplets_down', 'По три вниз'),
    ('thirds_up', 'Через ноту вверх (1-3, 2-4…)'),
    ('thirds_down', 'Через ноту вниз'),
    ('fours_up', 'По четыре вверх (1-2-3-4, 2-3-4-5…)'),
]


def build_pattern(pitches_up, key):
    """Из списка высот (по возрастанию, без повторов) строит последовательность."""
    up = list(pitches_up)
    down = list(reversed(up))
    n = len(up)
    if key == 'up':
        return up
    if key == 'down':
        return down
    if key == 'updown':
        return up + down[1:]
    if key in ('triplets_up', 'triplets_down'):
        base = up if key.endswith('up') else down
        return [base[i + k] for i in range(n - 2) for k in range(3)]
    if key in ('thirds_up', 'thirds_down'):
        base = up if key.endswith('up') else down
        return [base[i + k] for i in range(n - 2) for k in (0, 2)]
    if key == 'fours_up':
        return [up[i + k] for i in range(n - 3) for k in range(4)]
    raise ValueError('Неизвестный паттерн: %s' % key)


# =============================================================================
# Разбор аккордов
# =============================================================================

CHORD_RE = re.compile(r'^([A-G])([#b]?)(.*)$')
BASS_RE = re.compile(r'^([A-G])([#b]?)$')
# Допустимые «кирпичики» суффикса аккорда. Всё, что не разобралось целиком, —
# не аккорд (иначе «foo» превратилось бы в аккорд F).
SUFFIX_RE = re.compile(
    r'(?:major|minor|maj|min|dim|aug|sus2|sus4|sus|add9|add2|add4|add11|m7-5|'
    r'13|11|9|7|6|5|b5|#5|b9|#9|#11|b13|m|\+|ø|°|δ|△)*', re.IGNORECASE)


def _cap(s):
    return s[:1].upper() + s[1:]


def parse_chord(token):
    """Разбор аккорда: Am, F#m7, Cmaj7, G7, Bdim, Dm7b5, Asus4, E5, C/G …

    Возвращает словарь:
      root     — нота тоники (0..11)
      quality  — 'maj' | 'min' | 'dim' | 'pow' (квинтаккорд без терции)
      seventh  — None | 'b7' | 'maj7' | 'bb7'
      sus      — None | '2' | '4'
      bass     — нота баса для слэш-аккордов или None
      tones    — множество нот аккорда (0..11), включая септиму/бас
      vtype    — тип аппликатуры: maj/min/dom7/min7/maj7/dim/pow
      raw      — исходная запись
    """
    token = (token or '').strip()
    if not token:
        return None
    raw = _cap(token)
    main, slash, bass_part = raw.partition('/')
    bass = None
    if slash:
        bm = BASS_RE.match(_cap(bass_part.strip()))
        if not bm:
            return None
        bass = note_value(bm.group(1), bm.group(2))
    m = CHORD_RE.match(main)
    if not m:
        return None
    letter, acc, rest = m.groups()
    root = note_value(letter, acc)

    r = rest.strip()
    rl = r.lower().replace('(', '').replace(')', '').replace(' ', '')
    if not SUFFIX_RE.fullmatch(rl):
        return None

    half_dim = ('m7b5' in rl) or ('m7-5' in rl) or ('ø' in r) or ('min7b5' in rl)
    dim = half_dim or ('dim' in rl) or ('°' in r)
    has_maj = ('maj' in rl) or ('Δ' in r) or ('△' in r) or \
              (r.startswith('M') and not rl.startswith('min'))
    is_min = (not dim) and (rl.startswith('min') or
                            (rl.startswith('m') and not rl.startswith('maj')
                             and not r.startswith('M')))

    r3 = re.sub(r'add\d+', '', rl)
    power = (rl == '5')
    if 'sus2' in rl:
        sus = '2'
    elif 'sus' in rl:
        sus = '4'
    else:
        sus = None

    seventh = None
    if half_dim:
        seventh = 'b7'
    elif dim:
        seventh = 'bb7' if '7' in rl else None
    elif not power and re.search(r'(7|9|11|13)', r3):
        seventh = 'maj7' if has_maj else 'b7'

    sixth = (not dim) and bool(re.search(r'(?<!\d)6(?!\d)', r3))
    add9 = bool(re.search(r'add(9|2)', rl))
    add4 = ('add4' in rl) or ('add11' in rl)

    if power:
        quality = 'pow'
    elif dim:
        quality = 'dim'
    elif is_min:
        quality = 'min'
    else:
        quality = 'maj'

    if power:
        iv = {0, 7}
    else:
        if sus == '2':
            third = 2
        elif sus == '4':
            third = 5
        else:
            third = 3 if quality in ('min', 'dim') else 4
        aug = ('aug' in rl) or ('+' in rl) or ('#5' in rl)
        flat5 = 'b5' in rl
        fifth = 6 if (quality == 'dim' or flat5) else (8 if aug else 7)
        iv = {0, third, fifth}
    if seventh == 'b7':
        iv.add(10)
    elif seventh == 'maj7':
        iv.add(11)
    elif seventh == 'bb7':
        iv.add(9)
    if sixth:
        iv.add(9)
    if add9:
        iv.add(2)
    if add4:
        iv.add(5)
    for token_alt, interval in (('b9', 1), ('#9', 3), ('#11', 6), ('b13', 8)):
        if token_alt in rl:
            iv.add(interval)
    tones = set((root + x) % 12 for x in iv)
    if bass is not None:
        tones.add(bass)

    if power:
        vtype = 'pow'
    elif quality == 'dim':
        vtype = 'dim'
    elif quality == 'min':
        vtype = 'min7' if seventh == 'b7' else 'min'
    else:
        vtype = 'maj7' if seventh == 'maj7' else ('dom7' if seventh == 'b7' else 'maj')

    return {'root': root, 'quality': quality, 'seventh': seventh, 'sus': sus,
            'bass': bass, 'tones': tones, 'vtype': vtype, 'raw': raw}


def parse_progression(text):
    """Строка аккордов -> (список аккордов, список нераспознанных токенов).

    Разделители: пробел, запятая, точка с запятой, |, тире, стрелка.
    Слэш означает бас (C/G). Если «слэш-аккорд» не разбирается, а токен похож
    на запись вида Am/F/C/G, он делится по слэшам.
    """
    tokens = re.split(r'[\s,;|\-–—→>]+', (text or '').strip())
    chords, bad = [], []
    for t in tokens:
        t = t.strip()
        if not t:
            continue
        c = parse_chord(t)
        if c is None and '/' in t:
            parts = [p for p in t.split('/') if p]
            parsed = [parse_chord(p) for p in parts]
            if parts and all(parsed):
                chords.extend(parsed)
                continue
        if c is None:
            bad.append(t)
        else:
            chords.append(c)
    return chords, bad


def chord_tones(chord):
    """Множество нот аккорда (0..11): трезвучие + септима/секста/бас, если есть."""
    if 'tones' in chord:
        return set(chord['tones'])
    root, q = chord['root'], chord['quality']
    if q == 'min':
        return {root, (root + 3) % 12, (root + 7) % 12}
    if q == 'dim':
        return {root, (root + 3) % 12, (root + 6) % 12}
    return {root, (root + 4) % 12, (root + 7) % 12}


def chord_tone_names(chord):
    """Названия тонов аккорда по порядку от тоники, с правильными бемолями."""
    root = chord['root']
    minor = chord['quality'] in ('min', 'dim')
    flats = key_uses_flats(root, minor)
    ordered = sorted(chord_tones(chord), key=lambda v: (v - root) % 12)
    return [note_name(v, flats) for v in ordered]


# =============================================================================
# Аппликатуры аккордов (для бэкинг-трека)
# =============================================================================

# Смещения ладов относительно позиции баррэ; порядок струн: 6,5,4,3,2,1; None — не играет.
E_SHAPES = {
    'maj':  [0, 2, 2, 1, 0, 0],
    'min':  [0, 2, 2, 0, 0, 0],
    'dom7': [0, 2, 0, 1, 0, 0],
    'min7': [0, 2, 0, 0, 0, 0],
    'maj7': [0, 2, 1, 1, 0, 0],
    'pow':  [0, 2, 2, None, None, None],
}
A_SHAPES = {
    'maj':  [None, 0, 2, 2, 2, 0],
    'min':  [None, 0, 2, 2, 1, 0],
    'dom7': [None, 0, 2, 0, 2, 0],
    'min7': [None, 0, 2, 0, 1, 0],
    'maj7': [None, 0, 2, 1, 2, 0],
    'dim':  [None, 0, 1, 2, 1, None],
    'pow':  [None, 0, 2, 2, None, None],
}
D_SHAPES = {
    'maj':  [None, None, 0, 2, 3, 2],
    'min':  [None, None, 0, 2, 3, 1],
    'dom7': [None, None, 0, 2, 1, 2],
    'min7': [None, None, 0, 2, 1, 1],
    'maj7': [None, None, 0, 2, 2, 2],
}
# (имя, нота открытой струны корня, формы). При равенстве лада выигрывает E, затем A, затем D.
SHAPE_FAMILIES = [('E', 4, E_SHAPES), ('A', 9, A_SHAPES), ('D', 2, D_SHAPES)]


def chord_voicing(chord):
    """Аппликатура: самая низкая позиция среди форм E/A/D.

    Возвращает {'frets': [6 значений или None], 'midi': [ноты снизу вверх],
                'family': 'E'|'A'|'D', 'base': лад баррэ}.
    """
    vtype = chord['vtype']
    root = chord['root']
    best = None
    for fam, open_pc, shapes in SHAPE_FAMILIES:
        shape = shapes.get(vtype)
        if shape is None:
            continue
        base = (root - open_pc) % 12
        if best is None or base < best[0]:
            best = (base, shape, fam)
    if best is None:  # запасной вариант — простое трезвучие
        fallback = 'min' if chord['quality'] in ('min', 'dim') else 'maj'
        for fam, open_pc, shapes in SHAPE_FAMILIES:
            base = (root - open_pc) % 12
            if best is None or base < best[0]:
                best = (base, shapes[fallback], fam)
    base, shape, fam = best
    frets = [None if off is None else base + off for off in shape]
    midi = [STRING_MIDI_LOW_TO_HIGH[i] + f for i, f in enumerate(frets) if f is not None]
    return {'frets': frets, 'midi': midi, 'family': fam, 'base': base}


# =============================================================================
# Определение тональности
# =============================================================================

MAJOR_DEGREES = [0, 2, 4, 5, 7, 9, 11]
MAJOR_QUALITIES = ['maj', 'min', 'min', 'maj', 'maj', 'min', 'dim']


def diatonic_chords_for_major(key_root):
    return set(((key_root + d) % 12, q) for d, q in zip(MAJOR_DEGREES, MAJOR_QUALITIES))


def reduced_quality(q):
    if q in ('dim', 'min', 'pow'):
        return q
    return 'maj'


def detect_key(chords):
    """(лучшие мажорные тональности, лучший счёт, всего аккордов).

    Квинтаккорды (без терции) засчитываются, если их тоника диатонична.
    """
    if not chords:
        return [], 0, 0
    reduced = [(c['root'], reduced_quality(c['quality'])) for c in chords]
    scores = []
    for key_root in range(12):
        diatonic = diatonic_chords_for_major(key_root)
        roots = set(r for r, _ in diatonic)
        score = 0
        for r, q in reduced:
            if q == 'pow':
                score += 1 if r in roots else 0
            elif (r, q) in diatonic:
                score += 1
        scores.append((score, key_root))
    max_score = max(s for s, _ in scores)
    best = [k for s, k in scores if s == max_score]
    return best, max_score, len(reduced)


def _is_tonic_chord(chord, root, quality):
    q = reduced_quality(chord['quality'])
    return chord['root'] == root and q in (quality, 'pow')


def guess_tonic_flavor(chords, major_root):
    """'major' или 'minor': где «дом» прогрессии — на I или на vi."""
    if not chords:
        return 'major'
    minor_root = (major_root + 9) % 12
    for chord in (chords[0], chords[-1]):
        if _is_tonic_chord(chord, minor_root, 'min'):
            return 'minor'
        if _is_tonic_chord(chord, major_root, 'maj'):
            return 'major'
    count_i = sum(1 for c in chords if _is_tonic_chord(c, major_root, 'maj'))
    count_vi = sum(1 for c in chords if _is_tonic_chord(c, minor_root, 'min'))
    return 'minor' if count_vi > count_i else 'major'


def _tonic_affinity(chords, key_root):
    """Разрешение неоднозначности: выше счёт, если прогрессия «начинается/кончается» дома."""
    minor_root = (key_root + 9) % 12

    def home(ch):
        return _is_tonic_chord(ch, key_root, 'maj') or _is_tonic_chord(ch, minor_root, 'min')

    score = 0.0
    if home(chords[0]):
        score += 3
    if home(chords[-1]):
        score += 2
    score += 0.1 * sum(1 for c in chords if home(c))
    return score


def detect_modal(chords, major_root):
    """Модальный вамп. Прогрессия обычно зациклена, поэтому «домом» считаем первый
    аккорд, если он звучит не реже остальных, а в найденной мажорной тональности
    стоит на II (минорный — дорийский лад) или на V (мажорный — миксолидийский).
    Возвращает (лад, центр) или None."""
    if len(chords) < 2:
        return None
    first = chords[0]
    qf = reduced_quality(first['quality'])
    counts = {}
    for c in chords:
        key = (c['root'], reduced_quality(c['quality']))
        counts[key] = counts.get(key, 0) + 1
    if counts[(first['root'], qf)] < max(counts.values()):
        return None
    d = (first['root'] - major_root) % 12
    if d == 2 and qf == 'min':
        return 'dorian', first['root']
    if d == 7 and qf == 'maj':
        return 'mixolydian', first['root']
    return None


def analyze_key(chords):
    best, score, total = detect_key(chords)
    if not best:
        return None
    ranked = sorted(best, key=lambda k: -_tonic_affinity(chords, k))
    major_root = ranked[0]
    minor_root = (major_root + 9) % 12
    flavor = guess_tonic_flavor(chords, major_root)
    minor = (flavor == 'minor')
    tonic = minor_root if minor else major_root
    modal = None
    # модальный центр ищем, только если «дом» (I или vi) нигде не слышен
    has_home = any(_is_tonic_chord(c, major_root, 'maj') or _is_tonic_chord(c, minor_root, 'min')
                   for c in (chords[0], chords[-1]))
    if not has_home:
        found = detect_modal(chords, major_root)
        if found:
            modal, tonic = found
            minor = (modal == 'dorian')
            flavor = modal
    return {
        'major_root': major_root,
        'minor_root': minor_root,
        'flavor': flavor,
        'minor': minor,
        'modal': modal,
        'tonic': tonic,
        'score': score,
        'total': total,
        'confidence': score / total if total else 0.0,
        'ties': ranked[1:],
    }


# =============================================================================
# Функции аккордов (римские цифры)
# =============================================================================

DEGREE_NAMES = ['I', 'bII', 'II', 'bIII', 'III', 'IV', 'bV', 'V', 'bVI', 'VI', 'bVII', 'VII']

_MAJOR_FUNCS = {(0, 'maj'): 'I', (2, 'min'): 'ii', (4, 'min'): 'iii', (5, 'maj'): 'IV',
                (7, 'maj'): 'V', (9, 'min'): 'vi', (11, 'dim'): 'vii°'}
_MINOR_FUNCS = {(0, 'min'): 'i', (2, 'dim'): 'ii°', (3, 'maj'): 'III', (5, 'min'): 'iv',
                (7, 'min'): 'v', (8, 'maj'): 'VI', (10, 'maj'): 'VII'}
_MAJOR_BORROWED = {
    (10, 'maj'): ('bVII', 'заимствован из миксолидийского лада'),
    (5, 'min'): ('iv', 'заимствован из параллельного минора'),
    (3, 'maj'): ('bIII', 'заимствован из параллельного минора'),
    (8, 'maj'): ('bVI', 'заимствован из параллельного минора'),
    (2, 'maj'): ('II', 'вторичная доминанта (V/V)'),
    (9, 'maj'): ('VI', 'вторичная доминанта (V/ii)'),
    (4, 'maj'): ('III', 'вторичная доминанта (V/vi)'),
    (7, 'min'): ('v', 'минорная доминанта'),
    (0, 'min'): ('i', 'параллельный минор'),
}
_MINOR_BORROWED = {
    (7, 'maj'): ('V', 'мажорная доминанта (гармонический минор)'),
    (11, 'dim'): ('vii°', 'гармонический минор'),
    (5, 'maj'): ('IV', 'дорийская ступень: мажорная IV'),
    (2, 'min'): ('ii', 'дорийский минор'),
    (0, 'maj'): ('I', 'параллельный мажор / пикардийская терция'),
}
# В модальных вампах «свои» аккорды другие: для дорийского характерна мажорная IV,
# для миксолидийского — bVII.
_DORIAN_FUNCS = {(0, 'min'): 'i', (2, 'min'): 'ii', (3, 'maj'): 'bIII', (5, 'maj'): 'IV',
                 (7, 'min'): 'v', (9, 'dim'): 'vi°', (10, 'maj'): 'bVII'}
_MIXOLYDIAN_FUNCS = {(0, 'maj'): 'I', (2, 'min'): 'ii', (4, 'dim'): 'iii°', (5, 'maj'): 'IV',
                     (7, 'min'): 'v', (9, 'min'): 'vi', (10, 'maj'): 'bVII'}


def roman_numeral(chord, tonic, minor, modal=None):
    """(цифра, диатонический ли, пояснение) относительно тоники."""
    d = (chord['root'] - tonic) % 12
    q = reduced_quality(chord['quality'])
    if modal == 'dorian':
        funcs, borrowed = _DORIAN_FUNCS, {}
    elif modal == 'mixolydian':
        funcs, borrowed = _MIXOLYDIAN_FUNCS, {}
    else:
        funcs = _MINOR_FUNCS if minor else _MAJOR_FUNCS
        borrowed = _MINOR_BORROWED if minor else _MAJOR_BORROWED
    if q == 'pow':
        for (dd, _qq), name in funcs.items():
            if dd == d:
                return name, True, ''
        for (dd, _qq), (name, note) in borrowed.items():
            if dd == d:
                return name, False, note
        return DEGREE_NAMES[d], False, 'вне тональности'
    if (d, q) in funcs:
        return funcs[(d, q)], True, ''
    if (d, q) in borrowed:
        name, note = borrowed[(d, q)]
        return name, False, note
    name = DEGREE_NAMES[d]
    if q == 'min':
        name = name.lower()
    elif q == 'dim':
        name = name.lower() + '°'
    return name, False, 'вне тональности'


# =============================================================================
# Какую гамму брать
# =============================================================================

def local_scale_for_chord(chord):
    """Гамма «под этот аккорд»: (тоника, ключ лада, пояснение)."""
    root, q = chord['root'], chord['quality']
    if q == 'pow':
        return root, 'minor_pentatonic', 'нет терции: подойдёт и минорная, и мажорная пентатоника'
    if q == 'dim':
        return (root + 3) % 12, 'minor_pentatonic', 'минорная пентатоника от малой терции аккорда'
    if q == 'min':
        return root, 'minor_pentatonic', ''
    if chord['seventh'] == 'b7':
        return root, 'mixolydian', 'доминантовый аккорд: миксолидийский или блюзовая гамма'
    return root, 'major_pentatonic', ''


def coverage(chord, scale_root, scale_key):
    """Какие тона аккорда есть в гамме: (присутствуют, отсутствуют) — названия нот."""
    in_scale = scale_note_set(scale_root, scale_key)
    root = chord['root']
    flats = key_uses_flats(root, chord['quality'] in ('min', 'dim'))
    ordered = sorted(chord_tones(chord), key=lambda v: (v - root) % 12)
    present = [note_name(v, flats) for v in ordered if v in in_scale]
    missing = [note_name(v, flats) for v in ordered if v not in in_scale]
    return present, missing


def _has_dominant_blues(chords, tonic):
    dom = [c for c in chords if c['quality'] == 'maj' and c['seventh'] == 'b7']
    if len(dom) < 2:
        return False
    return all((c['root'] - tonic) % 12 in (0, 5, 7) for c in chords)


def suggest_scales(chords, key):
    """Список рекомендаций: основная первой. [{'root','scale','title','reason'}]."""
    tonic = key['tonic']
    major_root, minor_root = key['major_root'], key['minor_root']
    out = []

    def add(root, scale, reason):
        out.append({'root': root, 'scale': scale,
                    'title': scale_title(root, scale), 'reason': reason})

    if _has_dominant_blues(chords, tonic):
        add(tonic, 'blues', 'классика для блюза: минорная пентатоника + блю-нота b5')
        add(tonic, 'major_pentatonic', 'светлее и «кантри»-образнее')
        add(tonic, 'mixolydian', 'мягче: все 7 нот, хорошо ложатся на доминанты')
        return out

    if key.get('modal') == 'dorian':
        add(tonic, 'dorian', 'модальный вамп: «дом» — %s, звучит дорийский лад' % key_name(tonic, True))
        add(tonic, 'minor_pentatonic', 'надёжная пентатоника на том же центре')
        add(major_root, 'major_pentatonic',
            'те же ноты, что у пентатоники тональности %s мажор' % key_name(major_root))
        return out
    if key.get('modal') == 'mixolydian':
        add(tonic, 'mixolydian', 'модальный вамп: «дом» — %s, звучит миксолидийский лад' % key_name(tonic))
        add(tonic, 'major_pentatonic', 'надёжная пентатоника на том же центре (без 4-й и b7)')
        add(tonic, 'blues', 'рок-вариант: блюзовая гамма на том же центре')
        return out

    if key['minor']:
        add(minor_root, 'minor_pentatonic', 'основная: надёжно звучит над всей прогрессией')
        add(minor_root, 'natural_minor', 'добавляет 2 и b6 — полный минор')
        if any(c['quality'] == 'maj' and (c['root'] - tonic) % 12 == 5 for c in chords):
            add(minor_root, 'dorian', 'в прогрессии есть мажорная IV — подойдёт дорийский')
        add(minor_root, 'blues', 'блюзовый оттенок за счёт b5')
    else:
        add(major_root, 'major_pentatonic', 'основная: светлое звучание над мажорной прогрессией')
        add(minor_root, 'minor_pentatonic',
            'те же ноты, акцент на %s — привычные «рок-коробки»' % key_name(minor_root, True))
        if any(c['quality'] == 'maj' and (c['root'] - tonic) % 12 == 10 for c in chords):
            add(major_root, 'mixolydian', 'есть bVII — подойдёт миксолидийский')
    return out[:4]


def analyze_progression(chords):
    """Полный анализ прогрессии. None, если аккордов нет."""
    if not chords:
        return None
    key = analyze_key(chords)
    style = 'blues' if _has_dominant_blues(chords, key['tonic']) else None
    suggestions = suggest_scales(chords, key)
    primary = suggestions[0]
    rows, notes = [], []
    for i, ch in enumerate(chords):
        func, in_key, func_note = roman_numeral(ch, key['tonic'], key['minor'], key.get('modal'))
        present, missing = coverage(ch, primary['root'], primary['scale'])
        total = len(present) + len(missing)
        if not missing:
            cov = '✓ все %d' % total
        else:
            cov = '%d из %d, нет %s' % (len(present), total, ', '.join(missing))
        l_root, l_key, l_hint = local_scale_for_chord(ch)
        rows.append({
            'index': i, 'name': ch['raw'], 'func': func, 'in_key': in_key,
            'func_note': func_note,
            'tones_text': ' '.join(chord_tone_names(ch)),
            'coverage_text': cov, 'missing': missing,
            'local': (l_root, l_key), 'local_title': scale_title(l_root, l_key),
            'local_hint': l_hint,
        })
        if not in_key:
            notes.append('%s — %s: %s.' % (ch['raw'], func, func_note))
    return {'chords': chords, 'key': key, 'style': style, 'suggestions': suggestions,
            'primary': primary, 'rows': rows, 'notes': notes}


def describe_analysis(result, bad_tokens=None):
    """Текст для панели результата (список строк)."""
    key = result['key']
    lines = ['Распознанные аккорды: ' + ', '.join(c['raw'] for c in result['chords'])]
    if bad_tokens:
        lines.append('Не распознано (пропущено): ' + ', '.join(bad_tokens))
    lines.append('')
    if key['ties']:
        lines.append('Тональность определена неоднозначно, также подходят: ' +
                     ', '.join(key_name(k) + ' мажор' for k in key['ties']))
    major_n, minor_n = key_name(key['major_root']), key_name(key['minor_root'], True)
    lines.append('Тональность: %s мажор / %s минор (относительный). Совпадение аккордов '
                 'с диатоникой: %d из %d (%d%%).' % (
                     major_n, minor_n, key['score'], key['total'], round(key['confidence'] * 100)))
    if key.get('modal'):
        lad = 'дорийский' if key['modal'] == 'dorian' else 'миксолидийский'
        lines.append('Это похоже на модальный вамп: ноты берутся из %s мажора, но «дом» — '
                     '%s (%s лад).' % (major_n, key_name(key['tonic'], key['minor']), lad))
    if key['total'] < 2:
        lines.append('Внимание: введите больше аккордов (3-4+) — так определение надёжнее.')
    elif key['confidence'] < 0.6:
        lines.append('Внимание: прогрессия плохо вписывается в одну тональность (заимствованные '
                     'аккорды, модальный лад или модуляция) — результат приблизительный.')
    lines.append('')
    p = result['primary']
    names = scale_spelling(p['root'], p['scale'])
    notes = [names[(p['root'] + i) % 12] for i in SCALES[p['scale']]['intervals']]
    lines.append('Рекомендуемая гамма для соло: %s — %s.' % (p['title'], p['reason']))
    lines.append('  Ноты: ' + ' – '.join(notes))
    if len(result['suggestions']) > 1:
        lines.append('Другие варианты:')
        for s in result['suggestions'][1:]:
            lines.append('  • %s — %s' % (s['title'], s['reason']))
    if result['notes']:
        lines.append('')
        lines.append('Нетипичные для тональности аккорды:')
        for n in result['notes']:
            lines.append('  • ' + n)
    lines.append('')
    lines.append('Выберите аккорд в таблице — на грифе подсветятся его тона внутри гаммы '
                 '(оранжевое кольцо): это самые надёжные ноты для акцентов.')
    return lines
