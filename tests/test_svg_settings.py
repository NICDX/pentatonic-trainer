# -*- coding: utf-8 -*-
import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET

from pentatonic import settings as S
from pentatonic import svg_export as V
from pentatonic import theory as T

NS = '{http://www.w3.org/2000/svg}'


def expected_dot_count(root, scale_key):
    total = 0
    for pos in range(1, 6):
        fs, fe = T.position_window(root, scale_key, pos)
        total += sum(len(v) for v in T.frets_in_range(root, scale_key, fs, fe).values())
    total += sum(len(v) for v in T.frets_in_range(root, scale_key, 0, 15).values())
    return total


class TestSvg(unittest.TestCase):
    def parse(self, root, scale_key, mode='notes'):
        return ET.fromstring(V.build_cheatsheet_svg(root, scale_key, mode).encode('utf-8'))

    def dots(self, tree):
        return [c for c in tree.iter(NS + 'circle')
                if c.get('class') in ('note', 'root', 'tone')]

    def test_valid_xml_for_every_scale_and_root(self):
        for root in range(12):
            for key in T.SCALES:
                tree = self.parse(root, key)
                self.assertEqual(tree.tag, NS + 'svg')

    def test_dot_count_matches_theory(self):
        for root, key in ((9, 'minor_pentatonic'), (0, 'dorian'), (4, 'blues'), (10, 'major_pentatonic')):
            self.assertEqual(len(self.dots(self.parse(root, key))), expected_dot_count(root, key))

    def test_root_dots_are_red_and_color_tones_purple(self):
        tree = self.parse(9, 'blues')
        classes = [c.get('class') for c in self.dots(tree)]
        self.assertIn('root', classes)
        self.assertIn('tone', classes)       # блю-нота
        tree = self.parse(9, 'minor_pentatonic')
        self.assertNotIn('tone', [c.get('class') for c in self.dots(tree)])

    def test_labels_notes_and_degrees(self):
        texts = ''.join(t.text or '' for t in self.parse(9, 'minor_pentatonic').iter(NS + 'text'))
        self.assertIn('A – C – D – E – G', texts)
        tree = self.parse(9, 'minor_pentatonic', 'degrees')
        labels = [t.text for t in tree.iter(NS + 'text')]
        self.assertIn('b3', labels)
        self.assertIn('b7', labels)

    def test_flat_spelling_in_svg(self):
        tree = self.parse(10, 'major_pentatonic')   # Bb
        labels = [t.text for t in tree.iter(NS + 'text')]
        self.assertIn('Bb', labels)
        self.assertNotIn('A#', labels)

    def test_title_and_cyrillic_survive_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            path = V.save_cheatsheet(os.path.join(d, 'x.svg'), 9, 'minor_pentatonic')
            with open(path, 'rb') as fh:
                raw = fh.read().decode('utf-8')
            self.assertIn('A минорная пентатоника — шпаргалка', raw)
            ET.parse(path)


class TestSettings(unittest.TestCase):
    def test_defaults_when_missing_or_corrupt(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 's.json')
            self.assertEqual(S.load_settings(p), S.DEFAULTS)
            with open(p, 'w') as fh:
                fh.write('{not json')
            self.assertEqual(S.load_settings(p), S.DEFAULTS)

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 's.json')
            data = dict(S.DEFAULTS, root=4, scale='dorian', bpm=120, progression='Em C G D',
                        click=False, scale_mode='chord')
            self.assertTrue(S.save_settings(data, p))
            self.assertEqual(S.load_settings(p), data)

    def test_invalid_values_fall_back_individually(self):
        bad = {'root': 99, 'scale': 'nope', 'bpm': 'fast', 'sound': 'yes', 'beats': 3,
               'position': 'Позиция 9', 'progression': 5, 'click': False, 'root2': 1}
        got = S.validate(bad)
        for key in ('root', 'scale', 'bpm', 'sound', 'beats', 'position', 'progression'):
            self.assertEqual(got[key], S.DEFAULTS[key], key)
        self.assertFalse(got['click'])
        self.assertNotIn('root2', got)

    def test_bool_is_not_accepted_as_int(self):
        self.assertEqual(S.validate({'root': True})['root'], S.DEFAULTS['root'])
        self.assertEqual(S.validate({'bpm': True})['bpm'], S.DEFAULTS['bpm'])

    def test_non_dict_json(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 's.json')
            with open(p, 'w') as fh:
                json.dump([1, 2, 3], fh)
            self.assertEqual(S.load_settings(p), S.DEFAULTS)

    def test_save_to_unwritable_path_is_safe(self):
        self.assertFalse(S.save_settings(S.DEFAULTS, '/nonexistent_dir_xyz/s.json'))


if __name__ == '__main__':
    unittest.main()
