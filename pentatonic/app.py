# -*- coding: utf-8 -*-
"""Главное окно приложения «Пентатоника — тренажёр для гитары»."""

import random
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import settings as S
from .audio import RHYTHMS, SEQ_GAP, SoundEngine
from .svg_export import save_cheatsheet
from .theory import (PATTERNS, POSITION_LABELS, ROOT_CHOICES, SCALES, STRINGS_TOP_TO_BOTTOM,
                     analyze_progression, build_pattern, chord_tones, degree_of,
                     describe_analysis, frets_in_range, parse_progression, position_window,
                     scale_spelling, scale_title)
from .trainer import MODE_EAR, MODE_FRET, TrainerWindow

BG = '#f5f1e8'
WOOD = '#dcc9a3'
FRET_COLOR = '#5b4a36'
STRING_COLOR = '#2b2b2b'
ROOT_COLOR = '#d9463b'
NOTE_COLOR = '#2f6fb0'
TONE_COLOR = '#8e44ad'
CHORD_TONE_RING = '#f39c12'
TEXT_LIGHT = '#ffffff'
MARKER_COLOR = '#efe2bd'
FONT = 'Arial'

# Звук стартует чуть позже, чем мы запоминаем момент запуска: подсветку сдвигаем назад.
BACKING_LATENCY = 0.08

PATTERN_LABELS = dict(PATTERNS)
PATTERN_KEYS = {label: key for key, label in PATTERNS}
RHYTHM_LABELS = dict(RHYTHMS)
RHYTHM_KEYS = {label: key for key, label in RHYTHMS}

EXAMPLES = ['Am F C G', 'Em C G D', 'Dm7 G7 Cmaj7', 'A E F#m D', 'Am Dm E7 Am', 'C G Am F',
            'Em7 A7 Dmaj7', 'A7 D7 E7', 'Am D Am D', 'G F C G', 'Gm Eb Bb F', 'C Bb F C']


def _clamp_int(text, lo, hi, default):
    try:
        return max(lo, min(hi, int(float(str(text).strip()))))
    except (TypeError, ValueError):
        return default


class PentatonicApp(tk.Tk):
    def __init__(self, settings_path=None, clock=time.monotonic):
        super().__init__()
        self._settings_path = settings_path
        self._clock = clock
        self.title('Пентатоника — тренажёр для гитары')
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self._compact = sh < 900
        self._string_gap = 36 if self._compact else 46     # расстояние между струнами
        self._dot_r = 12 if self._compact else 14          # радиус «нотки» на грифе
        self.geometry('%dx%d' % (min(1160, sw - 20), min(960, sh - 70)))
        self.minsize(900, 600)
        self.configure(bg=BG)
        self.protocol('WM_DELETE_WINDOW', self.on_close)
        self._init_style()

        self.sound = SoundEngine()
        cfg = S.load_settings(settings_path)
        self._init_vars(cfg)

        # состояние разбора прогрессии
        self._progression_chords = []
        self._analysis = None
        self._suggestions = []
        self._focus_index = None
        self._focus_chord = None
        # состояние фретборда
        self._note_hitboxes = []
        self._anim_ids = []
        self._flash_after = set()
        # состояние бэкинг-трека
        self._backing_active = False
        self._backing_audio = False
        self._backing_info = None
        self._backing_t0 = 0.0
        self._backing_idx = -1
        self._backing_beat = -1
        self._tick_id = None
        self._warned_audio = False

        self._build_header()
        self._build_controls()
        self._build_fretboard()
        self._build_legend()
        self._build_notebook()

        self.chords_entry.insert(0, cfg['progression'])
        self.analyze_progression(apply_scale=False)
        self.draw()

    # ------------------------------------------------------------------ #
    # Инициализация
    # ------------------------------------------------------------------ #
    def _init_style(self):
        style = ttk.Style(self)
        try:
            style.theme_use('clam')
        except tk.TclError:
            pass
        for name in ('TFrame', 'TLabelframe', 'TNotebook'):
            style.configure(name, background=BG)
        style.configure('TLabelframe.Label', background=BG, font=(FONT, 10, 'bold'))
        for name in ('TLabel', 'TRadiobutton', 'TCheckbutton'):
            style.configure(name, background=BG, font=(FONT, 10))
        style.configure('TNotebook.Tab', font=(FONT, 10, 'bold'), padding=(12, 4))
        style.configure('Treeview', font=(FONT, 10), rowheight=22)
        style.configure('Treeview.Heading', font=(FONT, 10, 'bold'))

    def _init_vars(self, cfg):
        self.root_var = tk.StringVar(value=ROOT_CHOICES[cfg['root']])
        self.scale_display_to_key = {v['label']: k for k, v in SCALES.items()}
        self.scale_display_var = tk.StringVar(value=SCALES[cfg['scale']]['label'])
        self.position_var = tk.StringVar(value=cfg['position'])
        self.label_mode_var = tk.StringVar(value=cfg['label_mode'])
        self.sound_enabled_var = tk.BooleanVar(value=bool(cfg['sound'] and self.sound.available))
        self.tempo_var = tk.StringVar(value=cfg['tempo'])
        self.pattern_var = tk.StringVar(value=PATTERN_LABELS[cfg['pattern']])
        self.scale_mode_var = tk.StringVar(value=cfg['scale_mode'])
        self.bpm_var = tk.StringVar(value=str(cfg['bpm']))
        self.rhythm_var = tk.StringVar(value=RHYTHM_LABELS[cfg['rhythm']])
        self.beats_var = tk.StringVar(value=str(cfg['beats']))
        self.click_var = tk.BooleanVar(value=cfg['click'])
        self.follow_var = tk.BooleanVar(value=cfg['follow'])
        self.suggest_var = tk.StringVar()

    def collect_settings(self):
        return {
            'root': self.current_root(),
            'scale': self.current_scale_key(),
            'position': self.position_var.get(),
            'label_mode': self.label_mode_var.get(),
            'sound': bool(self.sound_enabled_var.get()),
            'tempo': self.tempo_var.get(),
            'pattern': PATTERN_KEYS.get(self.pattern_var.get(), 'updown'),
            'progression': self.chords_entry.get(),
            'bpm': _clamp_int(self.bpm_var.get(), 40, 220, 90),
            'rhythm': RHYTHM_KEYS.get(self.rhythm_var.get(), 'quarter'),
            'beats': _clamp_int(self.beats_var.get(), 2, 8, 4),
            'click': bool(self.click_var.get()),
            'follow': bool(self.follow_var.get()),
            'scale_mode': self.scale_mode_var.get(),
        }

    def on_close(self):
        S.save_settings(self.collect_settings(), self._settings_path)
        self.destroy()

    def destroy(self):
        """Гасим таймеры и звук, затем закрываем окно (безопасно вызывать повторно)."""
        try:
            self.stop_backing()
            self._cancel_animation()
            for after_id in list(self._flash_after):
                self.after_cancel(after_id)
            self._flash_after.clear()
        except tk.TclError:
            pass
        self.sound.cleanup()
        super().destroy()

    # ------------------------------------------------------------------ #
    # Построение интерфейса
    # ------------------------------------------------------------------ #
    def _build_header(self):
        text = ('Кликайте по нотам на грифе, чтобы услышать их.  Когда фокус на грифе: ← → — смена '
                'позиции, Пробел — играть/стоп прогрессию.')
        if not self._compact:   # на тесных экранах место дороже
            ttk.Label(self, text=text, foreground='#666666').pack(side='top', fill='x', padx=14,
                                                                  pady=(8, 0))

    def _build_controls(self):
        frame = ttk.LabelFrame(self, text='Гамма на грифе')
        frame.pack(side='top', fill='x', padx=10, pady=(6, 2))

        ttk.Label(frame, text='Тоника:').grid(row=0, column=0, padx=6, pady=6, sticky='w')
        root_combo = ttk.Combobox(frame, textvariable=self.root_var, values=ROOT_CHOICES,
                                  width=7, state='readonly')
        root_combo.grid(row=0, column=1, padx=4, pady=6)
        root_combo.bind('<<ComboboxSelected>>', lambda e: self.draw())

        ttk.Label(frame, text='Лад:').grid(row=0, column=2, padx=6, pady=6, sticky='w')
        scale_combo = ttk.Combobox(frame, textvariable=self.scale_display_var,
                                   values=[SCALES[k]['label'] for k in SCALES],
                                   width=30, state='readonly')
        scale_combo.grid(row=0, column=3, padx=4, pady=6)
        scale_combo.bind('<<ComboboxSelected>>', lambda e: self.draw())

        ttk.Label(frame, text='Позиция:').grid(row=0, column=4, padx=6, pady=6, sticky='w')
        pos_combo = ttk.Combobox(frame, textvariable=self.position_var, values=POSITION_LABELS,
                                 width=12, state='readonly')
        pos_combo.grid(row=0, column=5, padx=4, pady=6)
        pos_combo.bind('<<ComboboxSelected>>', lambda e: self.draw())

        label_frame = ttk.Frame(frame)
        label_frame.grid(row=0, column=6, padx=10)
        ttk.Label(label_frame, text='Показывать:').pack(side='left', padx=(0, 4))
        ttk.Radiobutton(label_frame, text='Ноты', variable=self.label_mode_var, value='notes',
                        command=self.draw).pack(side='left')
        ttk.Radiobutton(label_frame, text='Ступени', variable=self.label_mode_var, value='degrees',
                        command=self.draw).pack(side='left')

        self.sound_check = ttk.Checkbutton(frame, text='Звук', variable=self.sound_enabled_var)
        self.sound_check.grid(row=0, column=7, padx=10)
        if not self.sound.available:
            self.sound_check.configure(state='disabled')
            ttk.Label(frame, text='(аудио-плеер в системе не найден — звука не будет)',
                      foreground='#a33').grid(row=1, column=0, columnspan=8, sticky='w', padx=6)

        self.info_label = ttk.Label(self, text='', font=(FONT, 11, 'bold'), foreground='#333333')
        self.info_label.pack(side='top', fill='x', padx=14, pady=(2, 0))
        self.tip_label = ttk.Label(self, text='', font=(FONT, 9, 'italic'), foreground='#666666',
                                   wraplength=1100, justify='left')
        self.tip_label.pack(side='top', fill='x', padx=14, pady=(0, 2))

    def _build_fretboard(self):
        outer = ttk.Frame(self)
        outer.pack(side='top', fill='x', padx=10, pady=2)
        self.canvas = tk.Canvas(outer, bg=WOOD, height=300, highlightthickness=0, cursor='hand2',
                                takefocus=1)
        self.canvas.pack(side='top', fill='x')
        self.canvas.bind('<Button-1>', self.on_canvas_click)
        self.canvas.bind('<Left>', lambda e: self._shift_position(-1))
        self.canvas.bind('<Right>', lambda e: self._shift_position(1))
        self.canvas.bind('<space>', self._on_space)
        hbar = ttk.Scrollbar(outer, orient='horizontal', command=self.canvas.xview)
        hbar.pack(side='top', fill='x')
        self.canvas.configure(xscrollcommand=hbar.set)

    def _build_legend(self):
        row = ttk.Frame(self)
        row.pack(side='top', fill='x', padx=14, pady=(0, 2))
        self._legend_tone_bullet = None

        def item(color, text):
            bullet = tk.Label(row, text='●', fg=color, bg=BG, font=(FONT, 12))
            bullet.pack(side='left')
            label = tk.Label(row, text=text, bg=BG, font=(FONT, 9), fg='#444444')
            label.pack(side='left', padx=(0, 12))
            return bullet, label

        item(ROOT_COLOR, 'тоника')
        item(NOTE_COLOR, 'нота гаммы')
        self._legend_tone_bullet, self._legend_tone_label = item(
            TONE_COLOR, '«цветная» нота лада (отличает его от пентатоники)')
        item(CHORD_TONE_RING, 'оранжевое кольцо — тон выбранного аккорда')

    def _build_notebook(self):
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(side='top', fill='both', expand=True, padx=10, pady=(4, 8))
        tab1 = ttk.Frame(self.notebook)
        tab2 = ttk.Frame(self.notebook)
        self.notebook.add(tab1, text='Прогрессия и бэкинг-трек')
        self.notebook.add(tab2, text='Практика')
        self._build_progression_tab(tab1)
        self._build_practice_tab(tab2)

    def _build_progression_tab(self, tab):
        # Нижние ряды упаковываем ПЕРВЫМИ: если окно низкое, сжимается середина
        # (таблица и текст), а кнопки управления остаются на виду.
        self.backing_status = ttk.Label(tab, text='', foreground='#555555')
        self.backing_status.pack(side='bottom', fill='x', padx=10, pady=(0, 3))
        if not self.sound.available:
            self.backing_status.configure(
                text='Аудио-плеер не найден — «Играть» будет работать без звука (только подсветка).')

        brow = ttk.Frame(tab)
        brow.pack(side='bottom', fill='x', padx=8, pady=(4, 2))
        self.play_btn = ttk.Button(brow, text='▶ Играть прогрессию', command=self.toggle_backing)
        self.play_btn.pack(side='left', padx=(0, 8))
        ttk.Label(brow, text='Темп:').pack(side='left')
        ttk.Spinbox(brow, from_=40, to=220, width=5, textvariable=self.bpm_var).pack(side='left', padx=(2, 8))
        ttk.Label(brow, text='Ритм:').pack(side='left')
        ttk.Combobox(brow, textvariable=self.rhythm_var, values=[l for _, l in RHYTHMS],
                     state='readonly', width=20).pack(side='left', padx=(2, 8))
        ttk.Label(brow, text='Долей на аккорд:').pack(side='left')
        ttk.Combobox(brow, textvariable=self.beats_var, values=['2', '4', '8'],
                     state='readonly', width=3).pack(side='left', padx=(2, 8))
        ttk.Checkbutton(brow, text='Метроном', variable=self.click_var).pack(side='left', padx=4)
        ttk.Checkbutton(brow, text='Подсвечивать аккорды на грифе',
                        variable=self.follow_var).pack(side='left', padx=4)

        row = ttk.Frame(tab)
        row.pack(side='bottom', fill='x', padx=8, pady=(4, 0))
        ttk.Label(row, text='Гамма на грифе:').pack(side='left')
        ttk.Radiobutton(row, text='одна на всю прогрессию', variable=self.scale_mode_var,
                        value='global', command=self._on_scale_mode).pack(side='left', padx=(6, 2))
        ttk.Radiobutton(row, text='менять по аккордам', variable=self.scale_mode_var,
                        value='chord', command=self._on_scale_mode).pack(side='left', padx=2)
        ttk.Label(row, text='  Рекомендации:').pack(side='left')
        self.suggest_combo = ttk.Combobox(row, textvariable=self.suggest_var, state='readonly', width=34)
        self.suggest_combo.pack(side='left', padx=4)
        ttk.Button(row, text='Показать на грифе', command=self.apply_suggestion).pack(side='left', padx=3)

        top = ttk.Frame(tab)
        top.pack(side='top', fill='x', padx=8, pady=(8, 2))
        ttk.Label(top, text='Аккорды:').pack(side='left')
        self.chords_entry = ttk.Entry(top, width=42, font=(FONT, 10))
        self.chords_entry.pack(side='left', padx=6)
        self.chords_entry.bind('<Return>', lambda e: self.analyze_progression())
        ttk.Button(top, text='Определить', command=self.analyze_progression).pack(side='left', padx=3)
        ttk.Button(top, text='Пример', command=self.fill_example).pack(side='left', padx=3)
        ttk.Button(top, text='Снять выбор аккорда', command=self.clear_focus).pack(side='left', padx=3)
        ttk.Label(top, text='7, maj7, m7, dim, sus, 5, C/G',
                  foreground='#777777', font=(FONT, 9)).pack(side='left', padx=8)

        # середина: таблица аккордов слева, текстовый разбор справа (горизонтального места много)
        middle = ttk.Frame(tab)
        middle.pack(side='top', fill='both', expand=True, padx=8, pady=2)
        middle.columnconfigure(0, weight=3)
        middle.columnconfigure(1, weight=2)
        middle.rowconfigure(0, weight=1)

        table_frame = ttk.Frame(middle)
        table_frame.grid(row=0, column=0, sticky='nsew')
        columns = ('n', 'chord', 'func', 'tones', 'cov', 'local')
        self.table = ttk.Treeview(table_frame, columns=columns, show='headings', selectmode='browse',
                                  height=3 if self._compact else 5)
        for col, title, width, anchor in (
                ('n', '№', 30, 'center'), ('chord', 'Аккорд', 70, 'w'),
                ('func', 'Функция', 82, 'center'), ('tones', 'Тоны аккорда', 110, 'w'),
                ('cov', 'Есть в гамме?', 140, 'w'), ('local', 'Гамма под этот аккорд', 190, 'w')):
            self.table.heading(col, text=title)
            self.table.column(col, width=width, anchor=anchor, stretch=(col == 'local'))
        vbar = ttk.Scrollbar(table_frame, orient='vertical', command=self.table.yview)
        self.table.configure(yscrollcommand=vbar.set)
        vbar.pack(side='right', fill='y')
        self.table.pack(side='left', fill='both', expand=True)
        self.table.bind('<<TreeviewSelect>>', self._on_table_select)

        text_frame = ttk.Frame(middle)
        text_frame.grid(row=0, column=1, sticky='nsew', padx=(8, 0))
        self.result_text = tk.Text(text_frame, height=3 if self._compact else 5, width=40, wrap='word',
                                   font=(FONT, 10), bg='#ffffff', relief='flat', padx=8, pady=4)
        tbar = ttk.Scrollbar(text_frame, orient='vertical', command=self.result_text.yview)
        self.result_text.configure(yscrollcommand=tbar.set, state='disabled')
        tbar.pack(side='right', fill='y')
        self.result_text.pack(side='left', fill='both', expand=True)

    def _build_practice_tab(self, tab):
        row = ttk.Frame(tab)
        row.pack(side='top', fill='x', padx=10, pady=(12, 4))
        ttk.Label(row, text='Паттерн:').pack(side='left')
        ttk.Combobox(row, textvariable=self.pattern_var, values=[l for _, l in PATTERNS],
                     state='readonly', width=36).pack(side='left', padx=(4, 10))
        ttk.Label(row, text='Темп:').pack(side='left')
        ttk.Combobox(row, textvariable=self.tempo_var, values=list(S.TEMPO_CHOICES),
                     state='readonly', width=10).pack(side='left', padx=(4, 10))
        ttk.Button(row, text='▶ Проиграть позицию', command=self.play_pattern).pack(side='left')
        ttk.Label(tab, text='Ноты текущей позиции играются выбранным паттерном, на грифе подсвечивается '
                            'очередная нота. Без звука анимация тоже работает.',
                  foreground='#666666').pack(side='top', anchor='w', padx=12)

        row = ttk.Frame(tab)
        row.pack(side='top', fill='x', padx=10, pady=(16, 4))
        ttk.Button(row, text='Сохранить шпаргалку (SVG)', command=self.export_cheatsheet).pack(side='left')
        ttk.Label(row, text='Все 5 позиций текущей гаммы и весь гриф на одной странице — '
                            'откройте в браузере и распечатайте (Ctrl+P).',
                  foreground='#666666').pack(side='left', padx=10)

        row = ttk.Frame(tab)
        row.pack(side='top', fill='x', padx=10, pady=(16, 4))
        ttk.Button(row, text='Тренировка: назови ноту',
                   command=lambda: self.open_trainer(MODE_FRET)).pack(side='left')
        ttk.Button(row, text='Тренировка слуха: угадай ступень',
                   command=lambda: self.open_trainer(MODE_EAR)).pack(side='left', padx=8)
        ttk.Label(row, text='Слух тренируется на гамме, выбранной сверху.',
                  foreground='#666666').pack(side='left', padx=6)

    # ------------------------------------------------------------------ #
    # Состояние
    # ------------------------------------------------------------------ #
    def current_scale_key(self):
        return self.scale_display_to_key[self.scale_display_var.get()]

    def current_root(self):
        return ROOT_CHOICES.index(self.root_var.get())

    def set_scale(self, root, scale_key):
        self.root_var.set(ROOT_CHOICES[root])
        self.scale_display_var.set(SCALES[scale_key]['label'])

    def tempo_seconds(self):
        return {'Медленно': 0.42, 'Средне': 0.28, 'Быстро': 0.17}.get(self.tempo_var.get(), 0.28)

    def sound_on(self):
        return bool(self.sound_enabled_var.get() and self.sound.available)

    # ------------------------------------------------------------------ #
    # Отрисовка грифа
    # ------------------------------------------------------------------ #
    def draw(self):
        self._cancel_animation()
        root = self.current_root()
        scale_key = self.current_scale_key()
        pos_label = self.position_var.get()

        if pos_label == 'Весь гриф':
            box_start, box_end = 0, 15
            fret_start, fret_end = 0, 15
            spacing = 58
        else:
            idx = int(pos_label.split()[-1])
            box_start, box_end = position_window(root, scale_key, idx)
            fret_start = max(0, box_start - 1)
            fret_end = box_end + 1
            spacing = 100

        self._render(root, scale_key, fret_start, fret_end, box_start, box_end, spacing)
        self._update_info(root, scale_key, pos_label, box_start, box_end)

    def _render(self, root, scale_key, fret_start, fret_end, box_start, box_end, spacing):
        c = self.canvas
        c.delete('all')
        string_gap = self._string_gap
        margin_left, margin_top, margin_bottom = 76, 26 if self._compact else 30, 34
        n_frets = fret_end - fret_start
        total_width = margin_left + n_frets * spacing + 60
        total_height = margin_top + 5 * string_gap + margin_bottom
        c.configure(scrollregion=(0, 0, total_width, total_height),
                    width=min(total_width, 1000), height=total_height)
        top_y = margin_top
        bottom_y = margin_top + 5 * string_gap

        widths = [1, 1, 2, 2, 3, 3]
        for i, (name, _open, _idx, _midi) in enumerate(STRINGS_TOP_TO_BOTTOM):
            y = margin_top + i * string_gap
            c.create_line(margin_left, y, total_width - 40, y, fill=STRING_COLOR, width=widths[i])
            c.create_text(margin_left - 30, y, text=name, font=(FONT, 12, 'bold'))

        for f in range(fret_start, fret_end + 1):
            x = margin_left + (f - fret_start) * spacing
            c.create_line(x, top_y, x, bottom_y, fill=FRET_COLOR, width=5 if f == 0 else 1)
            c.create_text(x, bottom_y + 16, text=str(f), font=(FONT, 9))

        for f in (3, 5, 7, 9, 12, 15, 17, 19, 21, 24):
            if fret_start <= f <= fret_end:
                x = margin_left + (f - fret_start) * spacing
                rows = (1.5, 3.5) if f % 12 == 0 else (2.5,)
                for r in rows:
                    c.create_oval(x - 5, top_y + r * string_gap - 5, x + 5, top_y + r * string_gap + 5,
                                  fill=MARKER_COLOR, outline='')

        names = scale_spelling(root, scale_key)
        color_tones = set(SCALES[scale_key]['color_tones'])
        label_mode = self.label_mode_var.get()
        focus_tones = chord_tones(self._focus_chord) if self._focus_chord else set()
        frets_map = frets_in_range(root, scale_key, box_start, box_end)
        self._note_hitboxes = []

        for i, (_name, open_val, idx, midi_base) in enumerate(STRINGS_TOP_TO_BOTTOM):
            y = margin_top + i * string_gap
            for f in frets_map.get(idx, []):
                if f < fret_start or f > fret_end:
                    continue
                x = margin_left + (f - fret_start) * spacing
                val = (open_val + f) % 12
                if val == root:
                    color = ROOT_COLOR
                elif (val - root) % 12 in color_tones:
                    color = TONE_COLOR
                else:
                    color = NOTE_COLOR
                r = self._dot_r
                c.create_oval(x - r, y - r, x + r, y + r, fill=color, outline='#222222', width=1.2)
                txt = names[val] if label_mode == 'notes' else (degree_of(val, root, scale_key) or '')
                c.create_text(x, y, text=txt, fill=TEXT_LIGHT, font=(FONT, 9, 'bold'))
                if val in focus_tones:
                    c.create_oval(x - r - 5, y - r - 5, x + r + 5, y + r + 5,
                                  outline=CHORD_TONE_RING, width=3, tags='ring')
                self._note_hitboxes.append({'x': x, 'y': y, 'value': val, 'string_idx': idx,
                                            'fret': f, 'midi': midi_base + f})

    def _update_info(self, root, scale_key, pos_label, box_start, box_end):
        scale = SCALES[scale_key]
        names = scale_spelling(root, scale_key)
        notes_str = ' – '.join(names[(root + i) % 12] for i in scale['intervals'])
        degrees_str = ' – '.join(scale['degrees'])
        pos_info = 'весь гриф' if pos_label == 'Весь гриф' else 'лады %d–%d' % (box_start, box_end)
        title = scale_title(root, scale_key)
        text = '%s  |  Ступени: %s  |  Ноты: %s  |  %s' % (
            title[:1].upper() + title[1:], degrees_str, notes_str, pos_info)
        if self._focus_chord:
            text += '   |   тоны аккорда %s подсвечены' % self._focus_chord['raw']
        self.info_label.configure(text=text)
        self.tip_label.configure(text=scale['tip'])
        has_tones = bool(scale['color_tones'])
        self._legend_tone_bullet.configure(fg=TONE_COLOR if has_tones else BG)
        self._legend_tone_label.configure(
            text='«цветная» нота лада (отличает его от пентатоники)' if has_tones else '')

    # ------------------------------------------------------------------ #
    # Ноты, клавиатура, паттерны
    # ------------------------------------------------------------------ #
    def on_canvas_click(self, event):
        self.canvas.focus_set()
        if not self._note_hitboxes:
            return
        cx = self.canvas.canvasx(event.x)
        cy = self.canvas.canvasy(event.y)
        best, best_dist = None, 1e18
        for hb in self._note_hitboxes:
            d = (hb['x'] - cx) ** 2 + (hb['y'] - cy) ** 2
            if d < best_dist:
                best, best_dist = hb, d
        if best is None or best_dist > (self._dot_r + 8) ** 2:
            return
        self._flash(best, 180)
        if self.sound_on():
            self.sound.play_note(best['midi'])

    def _flash(self, hb, ms):
        r = self._dot_r + 5
        item = self.canvas.create_oval(hb['x'] - r, hb['y'] - r, hb['x'] + r, hb['y'] + r,
                                       outline='#ffffff', width=3)
        box = []

        def done():
            self._flash_after.discard(box[0])
            self._delete_item(item)

        box.append(self.after(ms, done))
        self._flash_after.add(box[0])

    def _delete_item(self, item):
        try:
            self.canvas.delete(item)
        except tk.TclError:
            pass

    def _shift_position(self, delta):
        pos = POSITION_LABELS.index(self.position_var.get())
        self.position_var.set(POSITION_LABELS[(pos + delta) % len(POSITION_LABELS)])
        self.draw()
        return 'break'

    def _on_space(self, _event):
        self.toggle_backing()
        return 'break'

    def _cancel_animation(self):
        for after_id in self._anim_ids:
            try:
                self.after_cancel(after_id)
            except tk.TclError:
                pass
        self._anim_ids = []

    def play_pattern(self):
        """Играет ноты текущей позиции выбранным паттерном и подсвечивает их на грифе."""
        self._cancel_animation()
        by_pitch = {}
        for hb in self._note_hitboxes:
            by_pitch.setdefault(hb['midi'], []).append(hb)
        sequence = build_pattern(sorted(by_pitch), PATTERN_KEYS[self.pattern_var.get()])
        if not sequence:
            return []
        note_dur = self.tempo_seconds()
        step_ms = int((note_dur + SEQ_GAP) * 1000)
        if self.sound_on():
            self.sound.play_sequence(sequence, note_dur=note_dur)
        for k, midi in enumerate(sequence):
            self._anim_ids.append(self.after(
                k * step_ms, lambda m=midi: self._flash_pitch(by_pitch[m], int(step_ms * 0.85))))
        return sequence

    def _flash_pitch(self, hitboxes, ms):
        for hb in hitboxes:
            self._flash(hb, ms)

    def export_cheatsheet(self, path=None):
        root, scale_key = self.current_root(), self.current_scale_key()
        if path is None:
            slug = ROOT_CHOICES[root].split('/')[0].replace('#', 'sharp')
            path = filedialog.asksaveasfilename(
                title='Сохранить шпаргалку', defaultextension='.svg',
                filetypes=[('SVG-изображение', '*.svg')],
                initialfile='cheatsheet_%s_%s.svg' % (slug, scale_key))
            if not path:
                return None
        try:
            save_cheatsheet(path, root, scale_key, self.label_mode_var.get())
        except OSError as exc:
            messagebox.showerror('Не удалось сохранить', str(exc))
            return None
        messagebox.showinfo('Готово', 'Шпаргалка сохранена:\n%s\n\nОткройте файл в браузере '
                                      'и распечатайте (Ctrl+P).' % path)
        return path

    def open_trainer(self, mode=MODE_FRET):
        return TrainerWindow(self, self, mode)

    # ------------------------------------------------------------------ #
    # Разбор прогрессии
    # ------------------------------------------------------------------ #
    def fill_example(self):
        self.chords_entry.delete(0, tk.END)
        self.chords_entry.insert(0, random.choice(EXAMPLES))
        self.analyze_progression()

    def _set_result_text(self, text):
        self.result_text.configure(state='normal')
        self.result_text.delete('1.0', tk.END)
        self.result_text.insert('end', text)
        self.result_text.configure(state='disabled')

    def _clear_table(self):
        self.table.delete(*self.table.get_children())

    def analyze_progression(self, apply_scale=True):
        self.stop_backing()
        chords, bad = parse_progression(self.chords_entry.get())
        self._progression_chords = chords
        self._focus_index = None
        self._focus_chord = None
        self._clear_table()

        if not chords:
            self._analysis = None
            self._suggestions = []
            self.suggest_combo.configure(values=())
            self.suggest_var.set('')
            self._set_result_text('Не удалось распознать ни одного аккорда.\n'
                                  'Пример: Am F C G  или  Em7, A7, Dmaj7, C/G')
            if apply_scale:
                self.draw()
            return None

        result = analyze_progression(chords)
        self._analysis = result
        self._suggestions = result['suggestions']
        self._set_result_text('\n'.join(describe_analysis(result, bad)))
        for row in result['rows']:
            func = row['func'] + ('' if row['in_key'] else '*')
            self.table.insert('', 'end', iid=str(row['index']), values=(
                row['index'] + 1, row['name'], func, row['tones_text'],
                row['coverage_text'], row['local_title']))
        labels = []
        for i, s in enumerate(self._suggestions):
            labels.append(s['title'] + (' (основная)' if i == 0 else ''))
        self.suggest_combo.configure(values=labels)
        self.suggest_var.set(labels[0])
        if apply_scale:
            primary = self._suggestions[0]
            self.set_scale(primary['root'], primary['scale'])
            self.draw()
        return result

    def selected_suggestion(self):
        if not self._suggestions:
            return None
        idx = self.suggest_combo.current()
        if idx < 0 or idx >= len(self._suggestions):
            idx = 0
        return self._suggestions[idx]

    def apply_suggestion(self):
        s = self.selected_suggestion()
        if s is None:
            messagebox.showinfo('Нет результата',
                                'Сначала введите аккорды и нажмите «Определить».')
            return
        self.set_scale(s['root'], s['scale'])
        self.position_var.set('Позиция 1')
        self.draw()

    def _on_scale_mode(self):
        if self._analysis is None:
            return
        if self.scale_mode_var.get() == 'global':
            s = self.selected_suggestion()
            if s:
                self.set_scale(s['root'], s['scale'])
        else:
            self._apply_chord_scale()
        self.draw()

    def _apply_chord_scale(self):
        if self._analysis is not None and self._focus_index is not None:
            root, key = self._analysis['rows'][self._focus_index]['local']
            self.set_scale(root, key)

    def _on_table_select(self, _event):
        sel = self.table.selection()
        if not sel:
            return
        idx = int(sel[0])
        if idx != self._focus_index:   # событие от программного выбора — игнорируем
            self.set_focus(idx)

    def set_focus(self, index):
        """Выбор аккорда прогрессии: подсвечивает его тона (и гамму — в режиме «по аккордам»)."""
        chords = self._progression_chords
        if index is None or not (0 <= index < len(chords)):
            self._focus_index = None
            self._focus_chord = None
            if self.table.selection():
                self.table.selection_remove(*self.table.selection())
        else:
            self._focus_index = index
            self._focus_chord = chords[index]
            if self.scale_mode_var.get() == 'chord':
                self._apply_chord_scale()
            if self.table.selection() != (str(index),):
                self.table.selection_set(str(index))
            self.table.see(str(index))
        self.draw()

    def clear_focus(self):
        self.set_focus(None)

    # ------------------------------------------------------------------ #
    # Бэкинг-трек
    # ------------------------------------------------------------------ #
    def backing_params(self):
        bpm = _clamp_int(self.bpm_var.get(), 40, 220, 90)
        self.bpm_var.set(str(bpm))
        beats = _clamp_int(self.beats_var.get(), 2, 8, 4)
        if beats not in (2, 4, 8):
            beats = 4
        self.beats_var.set(str(beats))
        rhythm = RHYTHM_KEYS.get(self.rhythm_var.get(), 'quarter')
        return bpm, beats, rhythm, bool(self.click_var.get())

    def toggle_backing(self):
        if self._backing_active:
            self.stop_backing()
        else:
            self.start_backing()

    def start_backing(self):
        if self._backing_active:
            return True
        if not self._progression_chords:
            self.analyze_progression()
        chords = self._progression_chords
        if not chords:
            return False
        bpm, beats, rhythm, click = self.backing_params()
        spb = 60.0 / bpm
        info = None
        if self.sound_on():
            self.config(cursor='watch')
            self.backing_status.configure(text='Готовлю бэкинг-трек…')
            self.update_idletasks()
            try:
                info = self.sound.render_backing(chords, bpm, beats, rhythm, click)
            except Exception as exc:  # диск, права, память — не роняем приложение
                self._warn_audio('Не удалось подготовить звук (%s). Играем без звука — '
                                 'только подсветка аккордов.' % exc)
            finally:
                self.config(cursor='')
        audio = False
        if info is not None:
            audio = self.sound.start_backing(info['path'])
            if not audio:
                self._warn_audio('Не удалось запустить воспроизведение. Играем без звука — '
                                 'только подсветка аккордов.')
        self._backing_info = {
            'bpm': bpm, 'beats': beats, 'spb': spb, 'chord_len': beats * spb,
            'loop_len': len(chords) * beats * spb,
            'total': info['total_seconds'] if info else None,
            'path': info['path'] if info else None,
        }
        self._backing_audio = audio
        self._backing_active = True
        self._backing_idx = -1
        self._backing_beat = -1
        self._backing_t0 = self._clock()
        self.play_btn.configure(text='■ Стоп')
        self._backing_tick()
        return True

    def stop_backing(self):
        if self._tick_id is not None:
            try:
                self.after_cancel(self._tick_id)
            except tk.TclError:
                pass
            self._tick_id = None
        self.sound.stop_backing()
        was_active = self._backing_active
        self._backing_active = False
        self._backing_audio = False
        if was_active:
            self.play_btn.configure(text='▶ Играть прогрессию')
            self.backing_status.configure(text='')

    def _warn_audio(self, message):
        if not self._warned_audio:
            self._warned_audio = True
            messagebox.showwarning('Звук', message)

    def _backing_elapsed(self):
        return self._clock() - self._backing_t0 - (BACKING_LATENCY if self._backing_audio else 0.0)

    def backing_tick_once(self):
        """Один шаг синхронизации: определяет аккорд и долю по прошедшему времени."""
        info = self._backing_info
        elapsed = self._backing_elapsed()
        if self._backing_audio:
            file_over = info['total'] is not None and elapsed >= info['total'] - 0.05
            died = not self.sound.backing_alive()
            if died and elapsed < 2.0:
                self.stop_backing()
                self._warn_audio('Плеер сразу завершил работу — звук не воспроизводится '
                                 '(проверьте устройство вывода звука).')
                return False
            if file_over or died:   # файл закончился — запускаем заново
                if not self.sound.start_backing(info['path']):
                    self.stop_backing()
                    return False
                self._backing_t0 = self._clock()
                elapsed = 0.0
        pos = max(0.0, elapsed) % info['loop_len']
        n = len(self._progression_chords)
        idx = min(n - 1, int(pos // info['chord_len']))
        beat = min(info['beats'] - 1, int((pos - idx * info['chord_len']) // info['spb']))
        if idx != self._backing_idx:
            self._backing_idx = idx
            if self.follow_var.get():
                self.set_focus(idx)
        if beat != self._backing_beat:
            self._backing_beat = beat
            self.backing_status.configure(text='Аккорд %s  ·  доля %d из %d%s' % (
                self._progression_chords[idx]['raw'], beat + 1, info['beats'],
                '' if self._backing_audio else '   (без звука)'))
        return True

    def _backing_tick(self):
        self._tick_id = None
        if not self._backing_active:
            return
        if self.backing_tick_once():
            self._tick_id = self.after(30, self._backing_tick)


def main():
    app = PentatonicApp()
    app.mainloop()
