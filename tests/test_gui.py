# -*- coding: utf-8 -*-
"""GUI-тесты. Нужен дисплей (на сервере: xvfb-run python -m unittest). Без дисплея пропускаются."""
import os
import shutil
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

try:
    import tkinter as tk
    _probe = tk.Tk()
    _probe.destroy()
    HAVE_DISPLAY = True
except Exception:  # нет tkinter или дисплея
    HAVE_DISPLAY = False

if HAVE_DISPLAY:
    from pentatonic import app as appmod
    from pentatonic import theory as T
    from pentatonic import trainer as trainermod

ROOTS = ['C', 'C#/Db', 'E', 'F', 'F#/Gb', 'A#/Bb']


class FakeProc(object):
    def __init__(self, alive=True):
        self.alive = alive
        self.terminated = False

    def poll(self):
        return None if self.alive else 0

    def terminate(self):
        self.terminated = True
        self.alive = False

    def wait(self, timeout=None):
        return 0


class Clock(object):
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@unittest.skipUnless(HAVE_DISPLAY, 'нет дисплея')
class GuiCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.settings_path = os.path.join(self.tmp, 's.json')
        self.clock = Clock()
        self.app = appmod.PentatonicApp(settings_path=self.settings_path, clock=self.clock)
        self.app.update()
        self.launched = []
        self.procs = []
        self.warnings = []
        patches = [
            mock.patch.object(appmod.messagebox, 'showwarning',
                              side_effect=lambda t, m: self.warnings.append(m)),
            mock.patch.object(appmod.messagebox, 'showinfo'),
            mock.patch.object(appmod.messagebox, 'showerror'),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        try:
            self.app.stop_backing()
            self.app.destroy()
        except tk.TclError:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake_audio(self, alive=True):
        """Подменяет запуск плеера: звук «есть», но никакого процесса не создаётся."""
        self.app.sound.available = True
        self.app.sound_enabled_var.set(True)

        def launch(path):
            self.launched.append(path)
            proc = FakeProc(alive)
            self.procs.append(proc)
            return proc
        self.app.sound._launch = launch

    def no_audio(self):
        self.app.sound.available = False
        self.app.sound_enabled_var.set(False)

    def ring_count(self):
        return len(self.app.canvas.find_withtag('ring'))

    def set_progression(self, text):
        self.app.chords_entry.delete(0, 'end')
        self.app.chords_entry.insert(0, text)
        return self.app.analyze_progression()


class TestStartup(GuiCase):
    def test_initial_state(self):
        a = self.app
        self.assertEqual(a.root_var.get(), 'A')
        self.assertEqual(len(a.table.get_children()), 4)
        self.assertEqual(len(a._note_hitboxes), 12)       # позиция 1 минорной пентатоники A
        self.assertIn('основная', a.suggest_var.get())

    def test_every_view_renders(self):
        a = self.app
        for root in ROOTS:
            a.root_var.set(root)
            for scale in T.SCALES.values():
                a.scale_display_var.set(scale['label'])
                for pos in T.POSITION_LABELS:
                    a.position_var.set(pos)
                    a.draw()
                    self.assertTrue(a._note_hitboxes, (root, scale['label'], pos))

    def test_flat_names_on_the_fretboard(self):
        a = self.app
        a.root_var.set('A#/Bb')
        a.scale_display_var.set(T.SCALES['major_pentatonic']['label'])
        a.position_var.set('Весь гриф')
        a.draw()
        texts = [a.canvas.itemcget(i, 'text') for i in a.canvas.find_all()
                 if a.canvas.type(i) == 'text']
        self.assertIn('Bb', texts)
        self.assertNotIn('A#', texts)

    def test_color_tones_and_legend(self):
        a = self.app
        a.scale_display_var.set(T.SCALES['blues']['label'])
        a.position_var.set('Весь гриф')
        a.draw()
        fills = [a.canvas.itemcget(i, 'fill') for i in a.canvas.find_all() if a.canvas.type(i) == 'oval']
        self.assertIn(appmod.TONE_COLOR, fills)
        self.assertIn('блю', a.tip_label.cget('text'))
        self.assertTrue(a._legend_tone_label.cget('text'))
        a.scale_display_var.set(T.SCALES['minor_pentatonic']['label'])
        a.draw()
        fills = [a.canvas.itemcget(i, 'fill') for i in a.canvas.find_all() if a.canvas.type(i) == 'oval']
        self.assertNotIn(appmod.TONE_COLOR, fills)
        self.assertEqual(a._legend_tone_label.cget('text'), '')

    def test_keyboard_position_switch(self):
        a = self.app
        self.assertEqual(a.position_var.get(), 'Позиция 1')
        a._shift_position(1)
        self.assertEqual(a.position_var.get(), 'Позиция 2')
        a._shift_position(-1)
        a._shift_position(-1)
        self.assertEqual(a.position_var.get(), 'Весь гриф')     # по кругу


class TestClicks(GuiCase):
    def test_click_plays_the_nearest_note(self):
        a = self.app
        self.fake_audio()
        hb = a._note_hitboxes[3]
        ev = mock.Mock(x=hb['x'] + 4, y=hb['y'] - 3)
        with mock.patch.object(a.sound, 'play_note') as play:
            a.on_canvas_click(ev)
            play.assert_called_once_with(hb['midi'])

    def test_click_far_from_notes_is_ignored(self):
        a = self.app
        self.fake_audio()
        ev = mock.Mock(x=5, y=5)
        with mock.patch.object(a.sound, 'play_note') as play:
            a.on_canvas_click(ev)
            play.assert_not_called()

    def test_click_without_sound_is_silent(self):
        a = self.app
        self.no_audio()
        hb = a._note_hitboxes[0]
        with mock.patch.object(a.sound, 'play_note') as play:
            a.on_canvas_click(mock.Mock(x=hb['x'], y=hb['y']))
            play.assert_not_called()

    def test_midi_of_clicked_note_matches_its_pitch_class(self):
        for hb in self.app._note_hitboxes:
            self.assertEqual(hb['midi'] % 12, hb['value'])


class TestProgression(GuiCase):
    def test_analysis_fills_table_and_applies_primary_scale(self):
        a = self.app
        a.scale_display_var.set(T.SCALES['dorian']['label'])
        res = self.set_progression('C G Am F')
        self.assertEqual(a.root_var.get(), 'C')
        self.assertEqual(a.scale_display_var.get(), T.SCALES['major_pentatonic']['label'])
        rows = [a.table.item(i, 'values') for i in a.table.get_children()]
        self.assertEqual([r[1] for r in rows], ['C', 'G', 'Am', 'F'])
        self.assertEqual([r[2] for r in rows], ['I', 'V', 'vi', 'IV'])
        self.assertEqual(res['primary']['scale'], 'major_pentatonic')

    def test_out_of_key_chords_are_starred(self):
        self.set_progression('C G Bb C')                 # bVII, заимствованный в мажоре
        funcs = [self.app.table.item(i, 'values')[2] for i in self.app.table.get_children()]
        self.assertEqual(funcs, ['I', 'V', 'bVII*', 'I'])

    def test_modal_vamp_chords_are_not_starred(self):
        self.set_progression('C Bb F C')                 # I-bVII-IV: миксолидийская схема
        funcs = [self.app.table.item(i, 'values')[2] for i in self.app.table.get_children()]
        self.assertEqual(funcs, ['I', 'bVII', 'IV', 'I'])

    def test_invalid_input(self):
        a = self.app
        self.set_progression('??? !!!')
        self.assertEqual(a.table.get_children(), ())
        self.assertIsNone(a._analysis)
        self.assertEqual(a.suggest_var.get(), '')
        self.assertIn('Не удалось', a.result_text.get('1.0', 'end'))

    def test_bad_tokens_are_reported(self):
        self.set_progression('Am foo F')
        self.assertIn('foo', self.app.result_text.get('1.0', 'end'))

    def test_focus_adds_rings_on_chord_tones_only(self):
        a = self.app
        self.set_progression('Am F C G')
        self.assertEqual(self.ring_count(), 0)
        a.set_focus(0)                                   # Am = A C E
        expected = [h for h in a._note_hitboxes if h['value'] in {9, 0, 4}]
        self.assertTrue(expected)
        self.assertEqual(self.ring_count(), len(expected))
        a.set_focus(1)                                   # F = F A C: в пентатонике A есть A, C
        expected = [h for h in a._note_hitboxes if h['value'] in {5, 9, 0}]
        self.assertEqual(self.ring_count(), len(expected))
        a.clear_focus()
        self.assertEqual(self.ring_count(), 0)
        self.assertIsNone(a._focus_chord)

    def test_seventh_chord_rings_include_the_seventh(self):
        a = self.app
        self.set_progression('Am7 Dm7')
        a.set_focus(0)                                   # A C E G; D из пентатоники — не тон аккорда
        expected = [h for h in a._note_hitboxes if h['value'] in {9, 0, 4, 7}]
        self.assertTrue(any(h['value'] == 7 for h in expected))   # септима G подсвечена
        self.assertEqual(self.ring_count(), len(expected))
        self.assertLess(self.ring_count(), len(a._note_hitboxes))

    def test_table_click_focuses_chord(self):
        a = self.app
        self.set_progression('Am F C G')
        a.table.selection_set('2')
        a.update()
        self.assertEqual(a._focus_index, 2)
        self.assertEqual(a._focus_chord['raw'], 'C')
        self.assertGreater(self.ring_count(), 0)

    def test_scale_mode_global_keeps_scale(self):
        a = self.app
        self.set_progression('Am F C G')
        a.scale_mode_var.set('global')
        a.set_focus(1)
        self.assertEqual((a.root_var.get(), a.scale_display_var.get()),
                         ('A', T.SCALES['minor_pentatonic']['label']))

    def test_scale_mode_chord_follows_chords(self):
        a = self.app
        self.set_progression('Am F C G7')
        a.scale_mode_var.set('chord')
        a._on_scale_mode()
        a.set_focus(1)                                   # F -> F мажорная пентатоника
        self.assertEqual(a.root_var.get(), 'F')
        self.assertEqual(a.scale_display_var.get(), T.SCALES['major_pentatonic']['label'])
        a.set_focus(3)                                   # G7 -> G миксолидийский
        self.assertEqual(a.root_var.get(), 'G')
        self.assertEqual(a.scale_display_var.get(), T.SCALES['mixolydian']['label'])
        a.set_focus(0)                                   # Am -> A минорная пентатоника
        self.assertEqual(a.root_var.get(), 'A')
        a.scale_mode_var.set('global')                   # вернулись к рекомендации
        a._on_scale_mode()
        self.assertEqual(a.scale_display_var.get(), T.SCALES['minor_pentatonic']['label'])

    def test_apply_suggestion(self):
        a = self.app
        self.set_progression('Am F C G')
        a.suggest_combo.current(1)                       # натуральный минор
        a.position_var.set('Позиция 3')
        a.apply_suggestion()
        self.assertEqual(a.scale_display_var.get(), T.SCALES['natural_minor']['label'])
        self.assertEqual(a.position_var.get(), 'Позиция 1')

    def test_example_button(self):
        self.app.fill_example()
        self.assertTrue(self.app._progression_chords)

    def test_blues_progression_recommends_blues(self):
        self.set_progression('A7 D7 E7')
        self.assertEqual(self.app.scale_display_var.get(), T.SCALES['blues']['label'])
        self.assertEqual(self.app.root_var.get(), 'A')


class TestBackingVisualOnly(GuiCase):
    def test_follows_chords_in_time(self):
        a = self.app
        self.no_audio()
        self.set_progression('Am F C G')
        a.bpm_var.set('120')
        a.beats_var.set('4')                             # аккорд = 2 с, круг = 8 с
        a.click_var.set(False)
        self.clock.t = 500.0
        self.assertTrue(a.start_backing())
        self.assertTrue(a._backing_active)
        self.assertEqual(a.play_btn.cget('text'), '■ Стоп')
        for dt, expected in ((0.0, 0), (1.9, 0), (2.1, 1), (4.5, 2), (7.9, 3), (8.1, 0), (10.5, 1)):
            self.clock.t = 500.0 + dt
            a.backing_tick_once()
            self.assertEqual(a._focus_index, expected, 'dt=%s' % dt)
        a.stop_backing()
        self.assertFalse(a._backing_active)
        self.assertEqual(a.play_btn.cget('text'), '▶ Играть прогрессию')

    def test_beat_counter_in_status(self):
        a = self.app
        self.no_audio()
        self.set_progression('Am F')
        a.bpm_var.set('60')                              # доля = 1 с
        a.beats_var.set('4')
        self.clock.t = 10.0
        a.start_backing()
        self.clock.t = 12.5
        a.backing_tick_once()
        self.assertIn('Am', a.backing_status.cget('text'))
        self.assertIn('доля 3 из 4', a.backing_status.cget('text'))
        self.assertIn('без звука', a.backing_status.cget('text'))
        self.clock.t = 14.2
        a.backing_tick_once()
        self.assertIn('F', a.backing_status.cget('text'))
        self.assertIn('доля 1 из 4', a.backing_status.cget('text'))

    def test_follow_off_keeps_focus(self):
        a = self.app
        self.no_audio()
        self.set_progression('Am F C G')
        a.follow_var.set(False)
        a.start_backing()
        self.clock.t += 3.0
        a.backing_tick_once()
        self.assertIsNone(a._focus_index)

    def test_chord_scale_mode_during_playback(self):
        a = self.app
        self.no_audio()
        self.set_progression('Am F C G')
        a.scale_mode_var.set('chord')
        a.bpm_var.set('120')
        a.start_backing()
        self.clock.t += 2.5                              # второй аккорд F
        a.backing_tick_once()
        self.assertEqual((a.root_var.get(), a.scale_display_var.get()),
                         ('F', T.SCALES['major_pentatonic']['label']))

    def test_start_without_chords_does_nothing(self):
        a = self.app
        self.no_audio()
        self.set_progression('???')
        self.assertFalse(a.start_backing())
        self.assertFalse(a._backing_active)

    def test_toggle_and_reanalysis_stops_playback(self):
        a = self.app
        self.no_audio()
        a.toggle_backing()
        self.assertTrue(a._backing_active)
        a.toggle_backing()
        self.assertFalse(a._backing_active)
        a.toggle_backing()
        a.analyze_progression()                          # новый разбор останавливает трек
        self.assertFalse(a._backing_active)

    def test_bpm_is_clamped(self):
        a = self.app
        a.bpm_var.set('9999')
        self.assertEqual(a.backing_params()[0], 220)
        a.bpm_var.set('abc')
        self.assertEqual(a.backing_params()[0], 90)
        a.bpm_var.set('5')
        self.assertEqual(a.backing_params()[0], 40)
        self.assertEqual(a.bpm_var.get(), '40')


class TestBackingWithAudio(GuiCase):
    def setUp(self):
        super(TestBackingWithAudio, self).setUp()
        self.fake_audio()

        def short(chords, bpm, beats, rhythm, click):
            from pentatonic import audio
            path = self.app.sound._make_path('backing')
            return audio.render_backing_file(path, chords, bpm, beats, rhythm, click,
                                             target_seconds=12)
        self.app.sound.render_backing = short

    def test_renders_and_starts_player(self):
        a = self.app
        self.set_progression('Am F C G')
        a.bpm_var.set('120')
        self.clock.t = 50.0
        self.assertTrue(a.start_backing())
        self.assertEqual(len(self.launched), 1)
        self.assertTrue(os.path.exists(self.launched[0]))
        self.assertTrue(a._backing_audio)
        a.stop_backing()
        self.assertTrue(self.procs[0].terminated)

    def test_latency_compensation(self):
        a = self.app
        self.set_progression('Am F C G')
        a.bpm_var.set('120')                             # аккорд = 2 с
        self.clock.t = 50.0
        a.start_backing()
        self.clock.t = 50.0 + 2.0 + 0.04                 # 2.04 с, но с поправкой 0.08 → ещё 1-й аккорд
        a.backing_tick_once()
        self.assertEqual(a._focus_index, 0)
        self.clock.t = 50.0 + 2.0 + 0.2
        a.backing_tick_once()
        self.assertEqual(a._focus_index, 1)

    def test_restarts_when_file_ends(self):
        a = self.app
        self.set_progression('Am F C G')
        a.bpm_var.set('120')                             # круг 8 с -> файл 16 с (2 круга)
        self.clock.t = 50.0
        a.start_backing()
        total = a._backing_info['total']
        self.assertAlmostEqual(total, 16.0, delta=0.1)
        self.clock.t = 50.0 + total + 0.5
        a.backing_tick_once()
        self.assertEqual(len(self.launched), 2)          # плеер запущен заново
        self.assertEqual(a._backing_t0, self.clock.t)    # часы синхронизации сброшены

    def test_player_dying_immediately_stops_with_warning(self):
        a = self.app
        self.fake_audio(alive=False)
        self.set_progression('Am F C G')
        self.clock.t = 50.0
        a.start_backing()
        self.clock.t = 50.5
        a.backing_tick_once()
        self.assertFalse(a._backing_active)
        self.assertEqual(len(self.warnings), 1)
        self.assertIn('не воспроизводится', self.warnings[0])

    def test_failed_launch_falls_back_to_visual_only(self):
        a = self.app
        a.sound._launch = lambda path: None
        self.set_progression('Am F C G')
        self.assertTrue(a.start_backing())
        self.assertTrue(a._backing_active)
        self.assertFalse(a._backing_audio)
        self.assertEqual(len(self.warnings), 1)

    def test_render_failure_falls_back_to_visual_only(self):
        a = self.app
        a.sound.render_backing = mock.Mock(side_effect=OSError('диск полон'))
        self.set_progression('Am F C G')
        self.assertTrue(a.start_backing())
        self.assertFalse(a._backing_audio)
        self.assertIn('диск полон', self.warnings[0])


class TestPatterns(GuiCase):
    def test_pattern_sequence_is_sorted_by_pitch(self):
        a = self.app
        self.no_audio()
        a.pattern_var.set(appmod.PATTERN_LABELS['updown'])
        seq = a.play_pattern()
        pitches = sorted(set(h['midi'] for h in a._note_hitboxes))
        self.assertEqual(seq, pitches + list(reversed(pitches))[1:])

    def test_all_patterns_run_for_all_positions(self):
        a = self.app
        self.no_audio()
        for pos in T.POSITION_LABELS:
            a.position_var.set(pos)
            a.draw()
            for key, label in T.PATTERNS:
                a.pattern_var.set(label)
                self.assertTrue(a.play_pattern(), (pos, key))
        a._cancel_animation()

    def test_pattern_plays_sound_and_animates(self):
        a = self.app
        self.fake_audio()
        a.tempo_var.set('Быстро')
        a.pattern_var.set(appmod.PATTERN_LABELS['up'])
        with mock.patch.object(a.sound, 'play_sequence') as play:
            seq = a.play_pattern()
            play.assert_called_once()
            self.assertEqual(play.call_args[0][0], seq)
        self.assertEqual(len(a._anim_ids), len(seq))
        before = len(a.canvas.find_all())
        deadline = time.time() + 0.6
        grew = False
        while time.time() < deadline:
            a.update()
            if len(a.canvas.find_all()) > before:
                grew = True
                break
            time.sleep(0.01)
        self.assertTrue(grew, 'подсветка нот не появилась')
        a._cancel_animation()

    def test_redraw_cancels_animation(self):
        a = self.app
        self.no_audio()
        a.play_pattern()
        self.assertTrue(a._anim_ids)
        a.draw()
        self.assertEqual(a._anim_ids, [])


class TestExportAndSettings(GuiCase):
    def test_export_svg(self):
        a = self.app
        a.root_var.set('E')
        a.scale_display_var.set(T.SCALES['dorian']['label'])
        path = a.export_cheatsheet(os.path.join(self.tmp, 'sheet.svg'))
        self.assertTrue(os.path.exists(path))
        tree = ET.parse(path)
        self.assertTrue(tree.getroot().tag.endswith('svg'))

    def test_settings_roundtrip_through_close(self):
        a = self.app
        a.root_var.set('E')
        a.scale_display_var.set(T.SCALES['dorian']['label'])
        a.position_var.set('Позиция 4')
        a.label_mode_var.set('degrees')
        a.bpm_var.set('133')
        a.rhythm_var.set(appmod.RHYTHM_LABELS['eighth'])
        a.beats_var.set('8')
        a.click_var.set(False)
        a.scale_mode_var.set('chord')
        a.chords_entry.delete(0, 'end')
        a.chords_entry.insert(0, 'Em C G D')
        a.on_close()
        self.assertTrue(os.path.exists(self.settings_path))
        b = appmod.PentatonicApp(settings_path=self.settings_path)
        try:
            b.update()
            self.assertEqual(b.root_var.get(), 'E')
            self.assertEqual(b.scale_display_var.get(), T.SCALES['dorian']['label'])
            self.assertEqual(b.position_var.get(), 'Позиция 4')
            self.assertEqual(b.label_mode_var.get(), 'degrees')
            self.assertEqual(b.bpm_var.get(), '133')
            self.assertEqual(b.rhythm_var.get(), appmod.RHYTHM_LABELS['eighth'])
            self.assertEqual(b.beats_var.get(), '8')
            self.assertFalse(b.click_var.get())
            self.assertEqual(b.scale_mode_var.get(), 'chord')
            self.assertEqual(b.chords_entry.get(), 'Em C G D')
            self.assertEqual(len(b.table.get_children()), 4)
            # анализ при старте НЕ перезаписывает сохранённые тонику и лад
            self.assertEqual(b.root_var.get(), 'E')
            self.assertEqual(b.scale_display_var.get(), T.SCALES['dorian']['label'])
        finally:
            b.on_close()

    def test_corrupt_settings_do_not_break_startup(self):
        with open(self.settings_path, 'w') as fh:
            fh.write('{{{{ not json')
        b = appmod.PentatonicApp(settings_path=self.settings_path)
        try:
            b.update()
            self.assertEqual(b.root_var.get(), 'A')
        finally:
            b.on_close()


class TestTrainer(GuiCase):
    def open(self, mode):
        w = self.app.open_trainer(mode)

        def close():
            try:
                w._close()
            except tk.TclError:   # приложение уже закрыто tearDown
                pass
        self.addCleanup(close)
        return w

    def test_fret_mode_scoring(self):
        self.no_audio()
        w = self.open(trainermod.MODE_FRET)
        self.assertEqual(len(w._answer_buttons), 12)
        self.assertTrue(w.check_answer(w.current['value']))
        self.assertEqual((w.correct, w.total), (1, 1))
        self.assertIsNone(w.check_answer(0))             # пока вопрос заблокирован — игнор
        w.new_question()
        wrong = (w.current['value'] + 1) % 12
        self.assertFalse(w.check_answer(wrong))
        self.assertEqual((w.correct, w.total), (1, 2))
        w.reset_score()
        self.assertEqual((w.correct, w.total), (0, 0))

    def test_fret_questions_are_consistent(self):
        self.no_audio()
        w = self.open(trainermod.MODE_FRET)
        for _ in range(60):
            w.new_question()
            c = w.current
            self.assertEqual(c['midi'] % 12, c['value'])
            self.assertTrue(0 <= c['fret'] <= 12)

    def test_ear_mode_needs_sound(self):
        self.no_audio()
        w = self.open(trainermod.MODE_EAR)
        self.assertIsNone(w.current)
        self.assertIsNone(w.check_answer(0))

    def test_ear_mode_with_sound(self):
        self.fake_audio()
        a = self.app
        a.root_var.set('D')
        a.scale_display_var.set(T.SCALES['minor_pentatonic']['label'])
        with mock.patch.object(a.sound, 'play_sequence') as play:
            w = self.open(trainermod.MODE_EAR)
            self.assertEqual([b.cget('text') for b in w._answer_buttons], ['1', 'b3', '4', '5', 'b7'])
            c = w.current
            self.assertEqual(c['tonic_midi'], 48 + 2)
            interval = T.SCALES['minor_pentatonic']['intervals'][c['index']]
            self.assertEqual(c['target_midi'], c['tonic_midi'] + interval)
            play.assert_called_with([c['tonic_midi'], c['target_midi']], note_dur=0.8)
            self.assertTrue(w.check_answer(c['index']))
            self.assertEqual((w.correct, w.total), (1, 1))

    def test_ear_mode_names_use_scale_spelling(self):
        self.fake_audio()
        a = self.app
        a.root_var.set('A#/Bb')
        a.scale_display_var.set(T.SCALES['major_pentatonic']['label'])
        w = self.open(trainermod.MODE_EAR)
        for _ in range(40):
            w.new_question()
            self.assertNotIn('#', w.current['name'])

    def test_switching_mode_resets_score(self):
        self.fake_audio()
        w = self.open(trainermod.MODE_FRET)
        w.check_answer(w.current['value'])
        w.mode_var.set(trainermod.MODE_EAR)
        w._on_mode()
        self.assertEqual((w.correct, w.total), (0, 0))
        self.assertEqual(len(w._answer_buttons), 5)


if __name__ == '__main__':
    unittest.main()
