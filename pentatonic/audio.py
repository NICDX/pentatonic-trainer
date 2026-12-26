# -*- coding: utf-8 -*-
"""Звук без сторонних библиотек.

* щипковая струна — алгоритм Карплуса-Стронга с дробной задержкой (all-pass),
  чтобы высота нот была точной, а не «плавала» на высоких ладах;
* бэкинг-трек — аккорды прогрессии (аппликатуры E/A/D-форм) с ритмом и метрономом,
  зацикленный для проигрывания;
* проигрывание WAV системным плеером (winsound / afplay / aplay / paplay / play / ffplay).
"""

import array
import math
import os
import platform
import random
import shutil
import subprocess
import sys
import tempfile
import wave

from .theory import chord_voicing

SAMPLE_RATE = 22050
SEQ_GAP = 0.015  # пауза между нотами в последовательности, с

RHYTHMS = [
    ('whole', 'Целая (1 удар)'),
    ('half', 'Половинные (2 удара)'),
    ('quarter', 'Четверти (4 удара)'),
    ('eighth', 'Восьмые (вниз-вверх)'),
]


def midi_to_freq(midi):
    return 440.0 * (2.0 ** ((midi - 69) / 12.0))


# =============================================================================
# Синтез струны
# =============================================================================

def karplus_strong(freq, duration, sample_rate=SAMPLE_RATE, tau=1.5, rng=None):
    """Щипковая струна. Возвращает список float в диапазоне примерно [-1, 1].

    Кольцо задержки + усреднение соседних сэмплов (затухание высоких гармоник) +
    all-pass для дробной части периода. Полная задержка петли равна sample_rate/freq.
    """
    rng = rng or random
    period = sample_rate / float(freq)
    n = max(2, int(period - 1.0))
    d = period - 0.5 - n               # дробная задержка, 0.5 <= d < 1.5
    c = (1.0 - d) / (1.0 + d)          # коэффициент all-pass
    decay = min(0.9995, math.exp(-1.0 / (freq * tau)))

    # возбуждение: сглаженный шум (мягче, чем «голый» белый шум)
    ring = [0.0] * n
    prev = 0.0
    for i in range(n):
        prev = 0.55 * rng.uniform(-1.0, 1.0) + 0.45 * prev
        ring[i] = prev
    peak = max(abs(x) for x in ring) or 1.0
    ring = [x / peak for x in ring]

    total = max(1, int(sample_rate * duration))
    out = [0.0] * total
    idx = 0
    last = ring[n - 1]
    ap_in = 0.0
    ap_out = 0.0
    for i in range(total):
        cur = ring[idx]
        out[i] = cur
        lp = decay * 0.5 * (cur + last)
        ap = c * (lp - ap_out) + ap_in
        ap_in = lp
        ap_out = ap
        ring[idx] = ap
        last = cur
        idx += 1
        if idx == n:
            idx = 0
    return out


def apply_envelope(samples, sample_rate=SAMPLE_RATE, attack=0.004, release=0.08):
    n = len(samples)
    a = max(1, int(sample_rate * attack))
    r = max(1, int(sample_rate * release))
    out = list(samples)
    for i in range(min(a, n)):
        out[i] *= i / a
    for i in range(min(r, n)):
        out[n - 1 - i] *= i / r
    return out


def floats_to_pcm(samples, volume=0.55):
    """float -> 16-bit PCM (little-endian) bytes."""
    arr = array.array('h', [int(max(-1.0, min(1.0, x * volume)) * 32767) for x in samples])
    if sys.byteorder == 'big':
        arr.byteswap()
    return arr.tobytes()


def write_wav_pcm(path, pcm, sample_rate=SAMPLE_RATE):
    with wave.open(path, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)


def write_wav(path, samples, sample_rate=SAMPLE_RATE, volume=0.55):
    write_wav_pcm(path, floats_to_pcm(samples, volume), sample_rate)


# =============================================================================
# Бэкинг-трек
# =============================================================================

def strum_pattern(rhythm, beats):
    """[(позиция в долях, громкость, направление)] для одного аккорда."""
    if rhythm == 'whole':
        return [(0.0, 1.0, 'down')]
    if rhythm == 'half':
        pts = [(0.0, 1.0, 'down')]
        if beats >= 2:
            pts.append((beats / 2.0, 0.8, 'down'))
        return pts
    if rhythm == 'quarter':
        return [(float(b), 1.0 if b == 0 else 0.75, 'down') for b in range(beats)]
    if rhythm == 'eighth':
        out = []
        for i in range(beats * 2):
            if i % 2 == 0:
                out.append((i / 2.0, 1.0 if i == 0 else 0.8, 'down'))
            else:
                out.append((i / 2.0, 0.5, 'up'))
        return out
    raise ValueError('Неизвестный ритм: %s' % rhythm)


def mix_into(buf, seg, start, gain):
    """Добавляет seg*gain в кольцевой буфер buf начиная с позиции start (с переносом через край)."""
    length = len(buf)
    if length == 0:
        return
    start %= length
    n = len(seg)
    pos = 0
    while pos < n:
        chunk = min(n - pos, length - start)
        part = seg[pos:pos + chunk]
        buf[start:start + chunk] = [b + gain * x for b, x in zip(buf[start:start + chunk], part)]
        pos += chunk
        start = (start + chunk) % length


def _click(sample_rate, accent):
    freq = 2000.0 if accent else 1400.0
    n = int(sample_rate * 0.04)
    amp = 0.30 if accent else 0.20
    return [amp * math.sin(2 * math.pi * freq * i / sample_rate) * math.exp(-i / (n * 0.25))
            for i in range(n)]


def render_backing_loop(chords, bpm, beats_per_chord=4, rhythm='quarter', click=True,
                        sample_rate=SAMPLE_RATE, rng=None):
    """Один круг прогрессии. Возвращает (список float, длительность в секундах).

    Хвосты струн переносятся через конец круга на его начало — зацикливание без щелчка.
    """
    if not chords:
        raise ValueError('Нужен хотя бы один аккорд')
    rng = rng or random.Random(12345)
    spb = 60.0 / bpm
    total_beats = len(chords) * beats_per_chord
    length = int(round(total_beats * spb * sample_rate))
    buf = [0.0] * length
    cache = {}
    pattern = strum_pattern(rhythm, beats_per_chord)

    def pluck(midi, dur):
        key = (midi, round(dur, 2))
        if key not in cache:
            s = karplus_strong(midi_to_freq(midi), dur, sample_rate, rng=rng)
            cache[key] = apply_envelope(s, sample_rate, release=min(0.25, dur * 0.4))
        return cache[key]

    for ci, ch in enumerate(chords):
        midis = chord_voicing(ch)['midi']
        for k, (pos, vel, direction) in enumerate(pattern):
            t = (ci * beats_per_chord + pos) * spb
            next_pos = pattern[k + 1][0] if k + 1 < len(pattern) else beats_per_chord
            dur = min(2.4, max(0.5, (next_pos - pos) * spb * 1.4))
            order = midis if direction == 'down' else list(reversed(midis))[:4]
            for j, m in enumerate(order):
                start = int((t + j * 0.012) * sample_rate)
                mix_into(buf, pluck(m, dur), start, vel * (1.0 - 0.05 * j))

    peak = max((abs(x) for x in buf), default=0.0)
    if peak > 0:
        scale = 0.7 / peak
        buf = [x * scale for x in buf]

    if click:
        clicks = {True: _click(sample_rate, True), False: _click(sample_rate, False)}
        for b in range(total_beats):
            mix_into(buf, clicks[b % beats_per_chord == 0], int(b * spb * sample_rate), 1.0)

    return buf, length / float(sample_rate)


def render_backing_file(path, chords, bpm, beats_per_chord=4, rhythm='quarter', click=True,
                        target_seconds=180, volume=0.8, sample_rate=SAMPLE_RATE):
    """Пишет WAV с многократно повторённым кругом прогрессии (~target_seconds)."""
    buf, loop_sec = render_backing_loop(chords, bpm, beats_per_chord, rhythm, click, sample_rate)
    pcm = floats_to_pcm(buf, volume)
    loops = max(1, int(math.ceil(target_seconds / loop_sec)))
    write_wav_pcm(path, pcm * loops, sample_rate)
    return {'path': path, 'loop_seconds': loop_sec, 'loops': loops,
            'total_seconds': loop_sec * loops, 'beat_seconds': 60.0 / bpm,
            'chord_seconds': beats_per_chord * 60.0 / bpm, 'chords': len(chords)}


# =============================================================================
# Проигрыватель
# =============================================================================

class SoundEngine:
    """Генерирует WAV-файлы и проигрывает их системным плеером."""

    PLAYERS = ('paplay', 'aplay', 'play', 'ffplay')

    def __init__(self):
        self.tmpdir = tempfile.mkdtemp(prefix='pentatonic_snd_')
        self.system = platform.system()
        self.available = self._detect_player()
        self._counter = 0
        self._procs = []
        self._backing_handle = None
        self._backing_on = False
        self._backing_path = None

    # --- определение плеера ---------------------------------------------------
    def _detect_player(self):
        if self.system == 'Windows':
            try:
                import winsound  # noqa: F401
                return True
            except ImportError:
                return False
        if self.system == 'Darwin':
            return shutil.which('afplay') is not None
        return any(shutil.which(p) for p in self.PLAYERS)

    def _player_args(self, path):
        if self.system == 'Darwin':
            return ['afplay', path]
        for p in self.PLAYERS:
            exe = shutil.which(p)
            if exe:
                if p == 'ffplay':
                    return [exe, '-nodisp', '-autoexit', '-loglevel', 'quiet', path]
                return [exe, path]
        return None

    def _launch(self, path):
        """Запускает воспроизведение асинхронно. Возвращает «ручку» или None."""
        try:
            if self.system == 'Windows':
                import winsound
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                return 'winsound'
            args = self._player_args(path)
            if not args:
                return None
            proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._procs.append(proc)
            return proc
        except Exception:
            return None

    # --- файлы -----------------------------------------------------------------
    def _make_path(self, prefix='tone'):
        self._counter += 1
        self._reap()
        if self._counter % 40 == 0:
            self._gc()
        return os.path.join(self.tmpdir, '%s_%d.wav' % (prefix, self._counter))

    def _reap(self):
        """Подбираем завершившиеся процессы плеера, чтобы не копились зомби."""
        self._procs = [p for p in self._procs if p.poll() is None]

    def _gc(self):
        try:
            files = [os.path.join(self.tmpdir, f) for f in os.listdir(self.tmpdir)]
            files = [f for f in files if f != self._backing_path]
            files.sort(key=os.path.getmtime)
            for f in files[:-20]:
                try:
                    os.remove(f)
                except OSError:
                    pass
        except OSError:
            pass

    # --- ноты ------------------------------------------------------------------
    def _notes_blocked(self):
        # winsound проигрывает один звук за раз: нота прервала бы бэкинг-трек
        return self._backing_on and self.system == 'Windows'

    def play_note(self, midi, duration=0.7, volume=0.55):
        if not self.available or self._notes_blocked():
            return False
        samples = karplus_strong(midi_to_freq(midi), duration)
        samples = apply_envelope(samples, release=duration * 0.45)
        path = self._make_path()
        write_wav(path, samples, volume=volume)
        return self._launch(path) is not None

    def sequence_samples(self, midi_list, note_dur=0.28):
        gap = [0.0] * int(SAMPLE_RATE * SEQ_GAP)
        out = []
        for midi in midi_list:
            s = karplus_strong(midi_to_freq(midi), note_dur)
            out.extend(apply_envelope(s, release=note_dur * 0.5))
            out.extend(gap)
        return out

    def play_sequence(self, midi_list, note_dur=0.28, volume=0.55):
        if not self.available or not midi_list or self._notes_blocked():
            return False
        path = self._make_path()
        write_wav(path, self.sequence_samples(midi_list, note_dur), volume=volume)
        return self._launch(path) is not None

    # --- бэкинг-трек -----------------------------------------------------------
    def render_backing(self, chords, bpm, beats_per_chord, rhythm, click):
        path = self._make_path('backing')
        self._backing_path = path
        return render_backing_file(path, chords, bpm, beats_per_chord, rhythm, click)

    def start_backing(self, path):
        self.stop_backing()
        handle = self._launch(path)
        self._backing_handle = handle
        self._backing_on = handle is not None
        return handle is not None

    def backing_alive(self):
        h = self._backing_handle
        if h is None:
            return False
        if h == 'winsound':
            return True  # состояние узнать нельзя — ориентируемся на длительность файла
        return h.poll() is None

    def stop_backing(self):
        h = self._backing_handle
        self._backing_handle = None
        self._backing_on = False
        if h is None:
            return
        try:
            if h == 'winsound':
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            else:
                h.terminate()
        except Exception:
            pass

    def cleanup(self):
        self.stop_backing()
        for p in self._procs:
            try:
                p.terminate()
            except Exception:
                pass
        for p in self._procs:       # дожидаемся завершения, чтобы не оставлять «зомби»
            try:
                p.wait(timeout=1)
            except Exception:
                pass
        self._procs = []
        shutil.rmtree(self.tmpdir, ignore_errors=True)
