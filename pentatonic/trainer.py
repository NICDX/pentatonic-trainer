# -*- coding: utf-8 -*-
"""Окно тренировки: «назови ноту на грифе» и «угадай ступень на слух»."""

import random
import tkinter as tk
from tkinter import ttk

from .theory import ROOT_CHOICES, SCALES, STRINGS_TOP_TO_BOTTOM, scale_spelling, scale_title

BG = '#f5f1e8'
WOOD = '#dcc9a3'
FRET_COLOR = '#5b4a36'
STRING_COLOR = '#2b2b2b'
MARKER_COLOR = '#efe2bd'
FONT = 'Arial'

MODE_FRET = 'fret'
MODE_EAR = 'ear'


class TrainerWindow(tk.Toplevel):
    """Режимы:
    * fret — на мини-грифе отмечен лад, нужно назвать ноту;
    * ear  — звучат тоника и загаданная нота лада, нужно назвать её ступень.
    """

    def __init__(self, master, app, mode=MODE_FRET):
        super().__init__(master)
        self.app = app
        self.sound = app.sound
        self.title('Тренировка')
        self.geometry('640x560')
        self.configure(bg=BG)
        self.resizable(False, False)

        self.correct = 0
        self.total = 0
        self.current = None
        self._locked = False
        self._after_id = None
        self._answer_buttons = []
        self.mode_var = tk.StringVar(value=mode)
        self.protocol('WM_DELETE_WINDOW', self._close)

        modes = ttk.Frame(self)
        modes.pack(pady=(10, 2))
        ttk.Radiobutton(modes, text='По грифу: назови ноту', variable=self.mode_var,
                        value=MODE_FRET, command=self._on_mode).pack(side='left', padx=8)
        self.ear_radio = ttk.Radiobutton(modes, text='На слух: угадай ступень', variable=self.mode_var,
                                         value=MODE_EAR, command=self._on_mode)
        self.ear_radio.pack(side='left', padx=8)

        self.hint_label = ttk.Label(self, text='', font=(FONT, 10), wraplength=600, justify='center')
        self.hint_label.pack(pady=(4, 2))

        self.canvas = tk.Canvas(self, bg=WOOD, width=580, height=230, highlightthickness=0)
        self.canvas.pack(pady=6)

        self.feedback_label = ttk.Label(self, text='', font=(FONT, 12, 'bold'))
        self.feedback_label.pack(pady=(2, 2))
        self.score_label = ttk.Label(self, text='', font=(FONT, 11))
        self.score_label.pack()

        self.answers_frame = ttk.Frame(self)
        self.answers_frame.pack(pady=8)

        ctrl = ttk.Frame(self)
        ctrl.pack(pady=6)
        ttk.Button(ctrl, text='Следующий вопрос', command=self.new_question).pack(side='left', padx=4)
        self.replay_btn = ttk.Button(ctrl, text='Повторить звук', command=self.replay)
        self.replay_btn.pack(side='left', padx=4)
        ttk.Button(ctrl, text='Сбросить счёт', command=self.reset_score).pack(side='left', padx=4)
        ttk.Button(ctrl, text='Закрыть', command=self._close).pack(side='left', padx=4)

        self._on_mode()
        self.grab_set()

    # ------------------------------------------------------------------ #
    @property
    def mode(self):
        return self.mode_var.get()

    def _ear_available(self):
        return bool(self.sound.available and self.app.sound_enabled_var.get())

    def _cancel_pending(self):
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None

    def _close(self):
        self.destroy()

    def destroy(self):
        self._cancel_pending()
        try:
            self.grab_release()
        except tk.TclError:
            pass
        super().destroy()

    def _on_mode(self):
        self._cancel_pending()
        self.reset_score()
        self._build_answers()
        if self.mode == MODE_EAR:
            self.title('Тренировка слуха: угадай ступень')
            self.replay_btn.state(['!disabled'])
        else:
            self.title('Тренировка: назови ноту на грифе')
            self.replay_btn.state(['disabled'])
        self.new_question()

    def _build_answers(self):
        for b in self._answer_buttons:
            b.destroy()
        self._answer_buttons = []
        if self.mode == MODE_EAR:
            labels = SCALES[self.app.current_scale_key()]['degrees']
            for i, text in enumerate(labels):
                b = ttk.Button(self.answers_frame, text=text, width=6,
                               command=lambda k=i: self.check_answer(k))
                b.grid(row=i // 7, column=i % 7, padx=3, pady=3)
                self._answer_buttons.append(b)
        else:
            for i, text in enumerate(ROOT_CHOICES):
                b = ttk.Button(self.answers_frame, text=text, width=6,
                               command=lambda k=i: self.check_answer(k))
                b.grid(row=i // 6, column=i % 6, padx=3, pady=3)
                self._answer_buttons.append(b)

    def reset_score(self):
        self.correct = 0
        self.total = 0
        self.score_label.configure(text='Правильно: 0 из 0')

    # ------------------------------------------------------------------ #
    def new_question(self):
        self._cancel_pending()
        self._locked = False
        self.canvas.delete('all')
        self.feedback_label.configure(text='', foreground='#333333')
        if self.mode == MODE_EAR:
            self._new_ear_question()
        else:
            self._new_fret_question()

    def _new_fret_question(self):
        self.hint_label.configure(text='На грифе отмечен лад — какая это нота?')
        string_idx = random.randint(0, 5)
        _name, open_val, _idx, midi_base = STRINGS_TOP_TO_BOTTOM[string_idx]
        fret = random.randint(0, 12)
        self.current = {'string_idx': string_idx, 'fret': fret,
                        'value': (open_val + fret) % 12, 'midi': midi_base + fret}
        self._draw_mini_fretboard(string_idx, fret)
        for b in self._answer_buttons:
            b.state(['!disabled'])

    def _new_ear_question(self):
        scale_key = self.app.current_scale_key()
        root = self.app.current_root()
        scale = SCALES[scale_key]
        spelled = scale_spelling(root, scale_key)
        self.hint_label.configure(
            text='Лад: %s. Сначала звучит тоника, затем загаданная нота — назовите её ступень.'
                 % scale_title(root, scale_key))
        if not self._ear_available():
            self.current = None
            self.canvas.create_text(290, 115, width=520, justify='center', font=(FONT, 13),
                                    text='Для тренировки слуха нужен звук.\nВключите «Звук» в главном окне '
                                         '(и убедитесь, что в системе есть аудио-плеер).')
            for b in self._answer_buttons:
                b.state(['disabled'])
            return
        idx = random.randrange(len(scale['intervals']))
        tonic_midi = 48 + root
        target_midi = tonic_midi + scale['intervals'][idx]
        self.current = {'index': idx, 'tonic_midi': tonic_midi, 'target_midi': target_midi,
                        'name': spelled[(root + scale['intervals'][idx]) % 12],
                        'degree': scale['degrees'][idx]}
        self.canvas.create_text(290, 100, font=(FONT, 40), text='♪')
        self.canvas.create_text(290, 170, width=520, justify='center', font=(FONT, 12),
                                text='Слушайте: тоника (ступень 1), затем загаданная нота.')
        for b in self._answer_buttons:
            b.state(['!disabled'])
        self.replay()

    def replay(self):
        if self.mode != MODE_EAR or not self.current or not self._ear_available():
            return
        self.sound.play_sequence([self.current['tonic_midi'], self.current['target_midi']],
                                 note_dur=0.8)

    def _draw_mini_fretboard(self, highlight_string, highlight_fret):
        c = self.canvas
        margin_left, margin_top, string_gap, spacing, n_frets = 55, 24, 34, 38, 12
        for i in range(6):
            y = margin_top + i * string_gap
            c.create_line(margin_left, y, margin_left + n_frets * spacing, y, fill=STRING_COLOR)
            c.create_text(margin_left - 28, y, text=STRINGS_TOP_TO_BOTTOM[i][0], font=(FONT, 10, 'bold'))
        for f in range(n_frets + 1):
            x = margin_left + f * spacing
            c.create_line(x, margin_top, x, margin_top + 5 * string_gap, fill=FRET_COLOR,
                          width=4 if f == 0 else 1)
            c.create_text(x, margin_top + 5 * string_gap + 14, text=str(f), font=(FONT, 8))
        for f in (3, 5, 7, 9):
            x = margin_left + f * spacing
            c.create_oval(x - 4, margin_top + 2.5 * string_gap - 4,
                          x + 4, margin_top + 2.5 * string_gap + 4, fill=MARKER_COLOR, outline='')
        x12 = margin_left + 12 * spacing
        for r in (1.5, 3.5):
            c.create_oval(x12 - 4, margin_top + r * string_gap - 4,
                          x12 + 4, margin_top + r * string_gap + 4, fill=MARKER_COLOR, outline='')
        x = margin_left + highlight_fret * spacing
        y = margin_top + highlight_string * string_gap
        c.create_oval(x - 13, y - 13, x + 13, y + 13, fill='#888888', outline='#222222', width=2)

    # ------------------------------------------------------------------ #
    def check_answer(self, answer):
        """answer: значение ноты 0..11 (по грифу) или индекс ступени (на слух)."""
        if self.current is None or self._locked:
            return None
        self._locked = True
        self.total += 1
        if self.mode == MODE_EAR:
            ok = (answer == self.current['index'])
            right = '%s (%s)' % (self.current['degree'], self.current['name'])
        else:
            ok = (answer == self.current['value'])
            right = ROOT_CHOICES[self.current['value']]
        if ok:
            self.correct += 1
            self.feedback_label.configure(text='Верно! Это %s' % right, foreground='#1e8449')
        else:
            self.feedback_label.configure(text='Неверно — правильный ответ: %s' % right,
                                          foreground='#c0392b')
        self.score_label.configure(text='Правильно: %d из %d' % (self.correct, self.total))
        if self.mode == MODE_FRET:
            if self.app.sound_enabled_var.get() and self.sound.available:
                self.sound.play_note(self.current['midi'], duration=0.5)
        self._after_id = self.after(1100, self.new_question)
        return ok
