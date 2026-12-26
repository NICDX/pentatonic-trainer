# -*- coding: utf-8 -*-
"""Интеграционные тесты с НАСТОЯЩИМИ процессами и таймерами tkinter.

Вместо звуковой карты — скрипт-пустышка под именем aplay: он пишет в лог, какой WAV ему дали,
и «играет» 60 секунд. Так проверяется реальный путь subprocess, без подмен _launch.
Только POSIX + нужен дисплей.
"""
import os
import shutil
import stat
import tempfile
import time
import unittest
import wave

try:
    import tkinter as tk
    _p = tk.Tk()
    _p.destroy()
    HAVE_DISPLAY = True
except Exception:
    HAVE_DISPLAY = False

POSIX = os.name == 'posix'


@unittest.skipUnless(HAVE_DISPLAY and POSIX, 'нужны дисплей и POSIX')
class TestRealProcesses(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin = os.path.join(self.tmp, 'bin')
        os.mkdir(self.bin)
        self.log = os.path.join(self.tmp, 'player.log')
        script = '#!/bin/sh\necho "$@" >> "%s"\nexec sleep 60\n' % self.log
        for name in ('paplay', 'aplay', 'play', 'ffplay', 'afplay'):
            path = os.path.join(self.bin, name)
            with open(path, 'w') as fh:
                fh.write(script)
            os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        self.old_path = os.environ['PATH']
        os.environ['PATH'] = self.bin + os.pathsep + self.old_path

    def tearDown(self):
        os.environ['PATH'] = self.old_path
        shutil.rmtree(self.tmp, ignore_errors=True)

    def logged(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as fh:
            return [line.strip() for line in fh if line.strip()]

    def wait_for(self, cond, timeout=3.0):
        end = time.time() + timeout
        while time.time() < end:
            if cond():
                return True
            time.sleep(0.02)
        return cond()

    def test_engine_note_and_backing_with_real_subprocess(self):
        from pentatonic import theory as T
        from pentatonic.audio import SoundEngine
        e = SoundEngine()
        try:
            self.assertTrue(e.available)
            self.assertTrue(e.play_note(57, duration=0.2))
            self.assertTrue(self.wait_for(lambda: len(self.logged()) == 1))
            wav = self.logged()[0].split()[-1]
            self.assertTrue(os.path.exists(wav))
            with wave.open(wav, 'rb') as wf:
                self.assertGreater(wf.getnframes(), 1000)

            chords = T.parse_progression('Am F')[0]
            info = e.render_backing(chords, 120, 2, 'whole', False)
            self.assertTrue(e.start_backing(info['path']))
            self.assertTrue(e.backing_alive())
            proc = e._backing_handle
            e.stop_backing()
            self.assertTrue(self.wait_for(lambda: proc.poll() is not None))
            self.assertFalse(e.backing_alive())
        finally:
            e.cleanup()

    def test_app_follows_chords_with_real_timers_and_clock(self):
        from pentatonic.app import PentatonicApp
        app = PentatonicApp(settings_path=os.path.join(self.tmp, 's.json'))
        try:
            app.update()
            self.assertTrue(app.sound.available)
            app.sound_enabled_var.set(True)
            app.chords_entry.delete(0, 'end')
            app.chords_entry.insert(0, 'Am F C G')
            app.analyze_progression()
            app.bpm_var.set('240')              # доля 0.25 с, аккорд 1 с
            app.beats_var.set('4')
            app.click_var.set(False)
            self.assertTrue(app.start_backing())
            self.assertTrue(app._backing_audio)
            self.assertTrue(self.wait_for(lambda: len(self.logged()) >= 1))   # плеер реально запущен

            seen = []
            end = time.time() + 4.6
            while time.time() < end:
                app.update()
                if not seen or seen[-1] != app._focus_index:
                    seen.append(app._focus_index)
                time.sleep(0.01)
            self.assertEqual(seen[:5], [0, 1, 2, 3, 0], seen)        # круг идёт по порядку и зацикливается
            self.assertIn('доля', app.backing_status.cget('text'))

            proc = app.sound._backing_handle
            app.stop_backing()
            self.assertTrue(self.wait_for(lambda: proc.poll() is not None))
            before = app._focus_index
            for _ in range(30):                 # после «Стоп» подсветка больше не двигается
                app.update()
                time.sleep(0.02)
            self.assertEqual(app._focus_index, before)
        finally:
            app.destroy()


if __name__ == '__main__':
    unittest.main()
