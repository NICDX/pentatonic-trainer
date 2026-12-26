# -*- coding: utf-8 -*-
import math
import os
import random
import tempfile
import unittest
import wave

from pentatonic import audio as A
from pentatonic import theory as T


def estimate_freq(samples, sr, f_guess):
    """Частота по автокорреляции с параболической интерполяцией пика."""
    lo = int(sr / (f_guess * 1.12))
    hi = int(sr / (f_guess * 0.89)) + 2
    seg = samples[int(0.02 * sr):int(0.02 * sr) + int(0.30 * sr)]
    n = len(seg)

    def ac(lag):
        return sum(seg[i] * seg[i + lag] for i in range(n - lag))

    vals = {lag: ac(lag) for lag in range(lo - 1, hi + 2)}
    best = max(range(lo, hi + 1), key=lambda l: vals[l])
    y0, y1, y2 = vals[best - 1], vals[best], vals[best + 1]
    denom = (y0 - 2 * y1 + y2)
    shift = 0.5 * (y0 - y2) / denom if denom else 0.0
    return sr / (best + shift)


class TestSynthesis(unittest.TestCase):
    def test_midi_to_freq(self):
        self.assertAlmostEqual(A.midi_to_freq(69), 440.0)
        self.assertAlmostEqual(A.midi_to_freq(40), 82.407, places=2)
        self.assertAlmostEqual(A.midi_to_freq(81), 880.0)

    def test_pitch_is_accurate_across_the_guitar_range(self):
        # от низкой E (E2) до 17-го лада на первой струне (~1.4 кГц)
        for midi in (40, 45, 50, 55, 59, 64, 69, 72, 76, 81):
            f = A.midi_to_freq(midi)
            s = A.karplus_strong(f, 0.4, rng=random.Random(7))
            est = estimate_freq(s, A.SAMPLE_RATE, f)
            cents = 1200 * math.log2(est / f)
            self.assertLess(abs(cents), 8, 'midi %d: %.1f центов' % (midi, cents))

    def test_length_and_amplitude(self):
        s = A.karplus_strong(220.0, 0.5, rng=random.Random(1))
        self.assertEqual(len(s), int(A.SAMPLE_RATE * 0.5))
        self.assertLessEqual(max(abs(x) for x in s), 1.01)
        self.assertGreater(max(abs(x) for x in s), 0.2)

    def test_note_decays(self):
        s = A.karplus_strong(196.0, 1.5, rng=random.Random(2))
        sr = A.SAMPLE_RATE
        early = max(abs(x) for x in s[:int(0.1 * sr)])
        late = max(abs(x) for x in s[-int(0.1 * sr):])
        self.assertLess(late, early * 0.6)

    def test_envelope_has_no_clicks(self):
        s = A.apply_envelope([1.0] * 5000)
        self.assertEqual(s[0], 0.0)
        self.assertEqual(s[-1], 0.0)

    def test_pcm_and_wav_roundtrip(self):
        s = [0.0, 0.5, -0.5, 1.0, -1.0, 2.0]   # 2.0 должно обрезаться
        pcm = A.floats_to_pcm(s, volume=1.0)
        self.assertEqual(len(pcm), 12)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.wav')
            A.write_wav(p, s, volume=1.0)
            with wave.open(p, 'rb') as wf:
                self.assertEqual((wf.getnchannels(), wf.getsampwidth(), wf.getframerate()),
                                 (1, 2, A.SAMPLE_RATE))
                self.assertEqual(wf.getnframes(), len(s))


class TestMixing(unittest.TestCase):
    def test_mix_into_simple(self):
        buf = [0.0] * 6
        A.mix_into(buf, [1.0, 1.0], 2, 0.5)
        self.assertEqual(buf, [0, 0, 0.5, 0.5, 0, 0])

    def test_mix_into_wraps_around_the_end(self):
        buf = [0.0] * 5
        A.mix_into(buf, [1.0, 2.0, 3.0, 4.0], 3, 1.0)
        self.assertEqual(buf, [3.0, 4.0, 0.0, 1.0, 2.0])

    def test_mix_into_segment_longer_than_buffer(self):
        buf = [0.0] * 3
        A.mix_into(buf, [1.0] * 7, 1, 1.0)
        self.assertEqual(sum(buf), 7.0)


class TestBacking(unittest.TestCase):
    def chords(self, text='Am F C G'):
        return T.parse_progression(text)[0]

    def test_strum_patterns(self):
        self.assertEqual(len(A.strum_pattern('whole', 4)), 1)
        self.assertEqual([p[0] for p in A.strum_pattern('half', 4)], [0.0, 2.0])
        self.assertEqual([p[0] for p in A.strum_pattern('quarter', 4)], [0, 1, 2, 3])
        eighth = A.strum_pattern('eighth', 2)
        self.assertEqual([p[0] for p in eighth], [0.0, 0.5, 1.0, 1.5])
        self.assertEqual([p[2] for p in eighth], ['down', 'up', 'down', 'up'])
        with self.assertRaises(ValueError):
            A.strum_pattern('nope', 4)

    def test_loop_length_matches_tempo(self):
        for bpm, beats in ((90, 4), (120, 2), (60, 8)):
            buf, sec = A.render_backing_loop(self.chords(), bpm, beats, 'quarter', True)
            expected = 4 * beats * 60.0 / bpm
            self.assertAlmostEqual(sec, expected, delta=2.0 / A.SAMPLE_RATE)
            self.assertEqual(len(buf), int(round(expected * A.SAMPLE_RATE)))

    def test_every_chord_segment_has_sound(self):
        buf, sec = A.render_backing_loop(self.chords(), 100, 4, 'quarter', False)
        seg = len(buf) // 4
        for i in range(4):
            part = buf[i * seg:(i + 1) * seg]
            rms = math.sqrt(sum(x * x for x in part) / len(part))
            self.assertGreater(rms, 0.02, 'аккорд %d тихий' % i)

    def test_peak_is_normalized(self):
        buf, _ = A.render_backing_loop(self.chords(), 100, 4, 'eighth', True)
        self.assertLessEqual(max(abs(x) for x in buf), 1.0)

    def test_click_adds_energy_on_the_beat(self):
        a, _ = A.render_backing_loop(self.chords('Am'), 80, 4, 'whole', False)
        b, _ = A.render_backing_loop(self.chords('Am'), 80, 4, 'whole', True)
        self.assertNotEqual(a, b)
        sr = A.SAMPLE_RATE
        i = int(2 * 60.0 / 80 * sr)
        diff = max(abs(x - y) for x, y in zip(a[i:i + 800], b[i:i + 800]))
        self.assertGreater(diff, 0.05)

    def test_tails_wrap_for_seamless_loop(self):
        buf, _ = A.render_backing_loop(self.chords('Am E'), 120, 1, 'whole', False)
        self.assertGreater(max(abs(x) for x in buf[:200]), 0.01)

    def test_file_is_valid_wav_with_whole_loops(self):
        with tempfile.TemporaryDirectory() as d:
            info = A.render_backing_file(os.path.join(d, 'b.wav'), self.chords(), 120, 4,
                                         'half', True, target_seconds=20)
            with wave.open(info['path'], 'rb') as wf:
                self.assertEqual(wf.getframerate(), A.SAMPLE_RATE)
                self.assertAlmostEqual(wf.getnframes() / float(A.SAMPLE_RATE),
                                       info['total_seconds'], delta=0.01)
            self.assertAlmostEqual(info['loop_seconds'], 8.0, delta=0.01)
            self.assertEqual(info['loops'], 3)
            self.assertAlmostEqual(info['chord_seconds'], 2.0)

    def test_empty_progression_rejected(self):
        with self.assertRaises(ValueError):
            A.render_backing_loop([], 90)

    def test_all_chord_types_render(self):
        for text in ('E5 A5', 'Cmaj7 Dm7 G7 Bdim', 'Asus4 Cadd9 F#m7b5 Bb'):
            buf, _ = A.render_backing_loop(self.chords(text), 110, 2, 'eighth', True)
            self.assertTrue(any(abs(x) > 0.05 for x in buf))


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


class TestEngine(unittest.TestCase):
    def setUp(self):
        self.e = A.SoundEngine()
        self.launched = []
        self.e.available = True
        self.e._launch = self.fake_launch

    def tearDown(self):
        self.e.cleanup()

    def fake_launch(self, path):
        self.assertTrue(os.path.exists(path))
        self.launched.append(path)
        return FakeProc()

    def test_play_note_creates_wav_and_launches(self):
        self.assertTrue(self.e.play_note(57, duration=0.2))
        self.assertEqual(len(self.launched), 1)
        with wave.open(self.launched[0], 'rb') as wf:
            self.assertGreater(wf.getnframes(), 1000)

    def test_play_sequence_length(self):
        self.assertTrue(self.e.play_sequence([57, 60, 62], note_dur=0.1))
        with wave.open(self.launched[0], 'rb') as wf:
            expected = 3 * (int(A.SAMPLE_RATE * 0.1) + int(A.SAMPLE_RATE * A.SEQ_GAP))
            self.assertEqual(wf.getnframes(), expected)

    def test_unavailable_engine_does_nothing(self):
        self.e.available = False
        self.assertFalse(self.e.play_note(57))
        self.assertFalse(self.e.play_sequence([57, 60]))
        self.assertEqual(self.launched, [])

    def test_backing_start_stop(self):
        chords = T.parse_progression('Am F')[0]
        info = self.e.render_backing(chords, 120, 2, 'whole', False)
        self.assertTrue(os.path.exists(info['path']))
        self.assertTrue(self.e.start_backing(info['path']))
        self.assertTrue(self.e.backing_alive())
        proc = self.e._backing_handle
        self.e.stop_backing()
        self.assertTrue(proc.terminated)
        self.assertFalse(self.e.backing_alive())

    def test_notes_blocked_during_backing_only_on_windows(self):
        self.e._backing_on = True
        self.e.system = 'Linux'
        self.assertTrue(self.e.play_note(57, duration=0.1))
        self.e.system = 'Windows'
        self.assertFalse(self.e.play_note(57, duration=0.1))
        self.assertFalse(self.e.play_sequence([57, 60]))

    def test_failed_launch_is_reported(self):
        self.e._launch = lambda path: None
        self.assertFalse(self.e.play_note(57, duration=0.1))
        self.assertFalse(self.e.start_backing(self.e._make_path()))

    def test_old_files_are_collected(self):
        for _ in range(130):
            p = self.e._make_path()
            open(p, 'wb').close()
        self.assertLess(len(os.listdir(self.e.tmpdir)), 70)


if __name__ == '__main__':
    unittest.main()
