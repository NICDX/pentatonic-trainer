# -*- coding: utf-8 -*-
import unittest

from pentatonic import theory as T


def chord(text):
    c = T.parse_chord(text)
    assert c is not None, text
    return c


class TestNotesAndSpelling(unittest.TestCase):
    def test_note_value_and_name(self):
        self.assertEqual(T.note_value('A'), 9)
        self.assertEqual(T.note_value('B', 'b'), 10)
        self.assertEqual(T.note_value('B', '#'), 0)
        self.assertEqual(T.note_name(10), 'A#')
        self.assertEqual(T.note_name(10, flats=True), 'Bb')

    def test_flat_keys_use_flats(self):
        names = T.scale_spelling(10, 'major_pentatonic')  # Bb
        self.assertEqual(sorted(names.values()), sorted(['Bb', 'C', 'D', 'F', 'G']))
        names = T.scale_spelling(7, 'minor_pentatonic')  # G minor pent: G Bb C D F
        self.assertEqual(names[10], 'Bb')

    def test_sharp_keys_use_sharps(self):
        names = T.scale_spelling(6, 'minor_pentatonic')  # F# minor pent
        self.assertEqual(sorted(names.values()), sorted(['F#', 'A', 'B', 'C#', 'E']))

    def test_mixolydian_uses_parent_key(self):
        names = T.scale_spelling(0, 'mixolydian')  # C mixolydian: Bb
        self.assertIn('Bb', names.values())
        names = T.scale_spelling(2, 'mixolydian')  # D mixolydian: F#
        self.assertIn('F#', names.values())

    def test_blues_blue_note_is_flat(self):
        self.assertIn('Eb', T.scale_spelling(9, 'blues').values())   # A blues
        self.assertIn('Bb', T.scale_spelling(4, 'blues').values())   # E blues
        self.assertNotIn('A#', T.scale_spelling(4, 'blues').values())

    def test_key_name(self):
        self.assertEqual(T.key_name(5), 'F')
        self.assertEqual(T.key_name(10), 'Bb')
        self.assertEqual(T.key_name(10, minor=True), 'Bb')   # Bb minor
        self.assertEqual(T.key_name(6, minor=True), 'F#')
        self.assertEqual(T.key_name(1), 'Db')
        self.assertEqual(T.key_name(1, minor=True), 'C#')

    def test_scale_title(self):
        self.assertEqual(T.scale_title(5, 'major_pentatonic'), 'F мажорная пентатоника')


class TestPositions(unittest.TestCase):
    def test_a_minor_pentatonic_reference_positions(self):
        expected = {1: (5, 8), 2: (7, 10), 3: (9, 12), 4: (12, 15), 5: (2, 5)}
        for i, win in expected.items():
            self.assertEqual(T.position_window(9, 'minor_pentatonic', i), win)

    def test_major_pentatonic_shares_shapes_with_relative_minor(self):
        for i in range(1, 6):
            self.assertEqual(T.position_window(0, 'major_pentatonic', i),
                             T.position_window(9, 'minor_pentatonic', i))
        self.assertEqual(T.scale_note_set(0, 'major_pentatonic'),
                         T.scale_note_set(9, 'minor_pentatonic'))

    def test_every_position_has_notes_on_every_string(self):
        for root in range(12):
            for key in T.SCALES:
                for pos in range(1, 6):
                    fs, fe = T.position_window(root, key, pos)
                    self.assertGreaterEqual(fs, 0)
                    fm = T.frets_in_range(root, key, fs, fe)
                    for s in range(1, 7):
                        self.assertTrue(fm[s], (root, key, pos, s))

    def test_degrees(self):
        self.assertEqual(T.degree_of(9, 9, 'minor_pentatonic'), '1')
        self.assertEqual(T.degree_of(0, 9, 'minor_pentatonic'), 'b3')
        self.assertIsNone(T.degree_of(1, 9, 'minor_pentatonic'))


class TestPatterns(unittest.TestCase):
    def test_patterns(self):
        up = [1, 2, 3, 4, 5]
        self.assertEqual(T.build_pattern(up, 'up'), up)
        self.assertEqual(T.build_pattern(up, 'down'), [5, 4, 3, 2, 1])
        self.assertEqual(T.build_pattern(up, 'updown'), [1, 2, 3, 4, 5, 4, 3, 2, 1])
        self.assertEqual(T.build_pattern(up, 'triplets_up'), [1, 2, 3, 2, 3, 4, 3, 4, 5])
        self.assertEqual(T.build_pattern(up, 'thirds_up'), [1, 3, 2, 4, 3, 5])
        self.assertEqual(T.build_pattern(up, 'thirds_down'), [5, 3, 4, 2, 3, 1])
        self.assertEqual(T.build_pattern(up, 'fours_up'), [1, 2, 3, 4, 2, 3, 4, 5])
        with self.assertRaises(ValueError):
            T.build_pattern(up, 'nope')

    def test_all_declared_patterns_work(self):
        for key, _label in T.PATTERNS:
            self.assertTrue(T.build_pattern(list(range(8)), key))


class TestChordParsing(unittest.TestCase):
    def test_triads(self):
        c = chord('Am')
        self.assertEqual((c['root'], c['quality'], c['vtype']), (9, 'min', 'min'))
        c = chord('C')
        self.assertEqual((c['root'], c['quality'], c['vtype']), (0, 'maj', 'maj'))
        c = chord('Bb')
        self.assertEqual((c['root'], c['quality']), (10, 'maj'))
        c = chord('Bbm')
        self.assertEqual((c['root'], c['quality']), (10, 'min'))
        c = chord('F#m')
        self.assertEqual((c['root'], c['quality']), (6, 'min'))
        self.assertEqual(chord('am')['quality'], 'min')   # строчная первая буква

    def test_sevenths(self):
        self.assertEqual(chord('G7')['vtype'], 'dom7')
        self.assertEqual(chord('G7')['tones'], {7, 11, 2, 5})
        self.assertEqual(chord('Cmaj7')['vtype'], 'maj7')
        self.assertEqual(chord('Cmaj7')['tones'], {0, 4, 7, 11})
        self.assertEqual(chord('CM7')['seventh'], 'maj7')
        self.assertEqual(chord('Am7')['vtype'], 'min7')
        self.assertEqual(chord('Am7')['tones'], {9, 0, 4, 7})
        self.assertEqual(chord('Cmin7')['quality'], 'min')
        self.assertEqual(chord('Dm9')['seventh'], 'b7')

    def test_dim_and_half_dim(self):
        c = chord('Bdim')
        self.assertEqual((c['quality'], c['tones']), ('dim', {11, 2, 5}))
        c = chord('Dm7b5')
        self.assertEqual((c['quality'], c['seventh']), ('dim', 'b7'))
        self.assertEqual(c['tones'], {2, 5, 8, 0})
        self.assertEqual(chord('B°7')['seventh'], 'bb7')

    def test_sus_add_power_sixth(self):
        self.assertEqual(chord('Asus4')['tones'], {9, 2, 4})
        self.assertEqual(chord('Asus2')['tones'], {9, 11, 4})
        self.assertEqual(chord('Cadd9')['tones'], {0, 4, 7, 2})
        self.assertEqual(chord('E5')['quality'], 'pow')
        self.assertEqual(chord('E5')['tones'], {4, 11})
        self.assertEqual(chord('C6')['tones'], {0, 4, 7, 9})

    def test_alterations(self):
        rel = {(t - 7) % 12 for t in chord('G7#9')['tones']}       # интервалы от тоники G
        self.assertEqual(rel, {0, 4, 7, 10, 3})                     # 1, 3, 5, b7 и #9 (= малая терция)
        self.assertEqual(chord('Caug')['tones'], {0, 4, 8})
        rel = {(t - 7) % 12 for t in chord('G7b5')['tones']}
        self.assertIn(6, rel)
        self.assertNotIn(7, rel)

    def test_slash_chord(self):
        c = chord('C/G')
        self.assertEqual((c['root'], c['bass']), (0, 7))
        c = chord('Am/G')
        self.assertIn(7, c['tones'])
        self.assertIsNone(T.parse_chord('C/H'))

    def test_invalid(self):
        for bad in ('', 'X', 'H7', '123', '/G', 'foo', 'Banana', 'Cxyz'):
            self.assertIsNone(T.parse_chord(bad), bad)

    def test_progression_separators(self):
        for text in ('Am F C G', 'Am, F, C, G', 'Am - F - C - G', 'Am-F-C-G',
                     'Am | F | C | G', 'Am → F → C → G', 'Am/F/C/G'):
            chords, bad = T.parse_progression(text)
            self.assertEqual([c['raw'] for c in chords], ['Am', 'F', 'C', 'G'], text)
            self.assertEqual(bad, [], text)

    def test_progression_slash_chord_not_split(self):
        chords, bad = T.parse_progression('C C/G Am F')
        self.assertEqual([c['raw'] for c in chords], ['C', 'C/G', 'Am', 'F'])
        self.assertEqual(chords[1]['bass'], 7)

    def test_progression_reports_bad_tokens(self):
        chords, bad = T.parse_progression('Am ??? F foo')
        self.assertEqual([c['raw'] for c in chords], ['Am', 'F'])
        self.assertEqual(bad, ['???', 'foo'])

    def test_chord_tone_names_use_flats(self):
        self.assertEqual(T.chord_tone_names(chord('Bb')), ['Bb', 'D', 'F'])
        self.assertEqual(T.chord_tone_names(chord('Gm')), ['G', 'Bb', 'D'])
        self.assertEqual(T.chord_tone_names(chord('F#m')), ['F#', 'A', 'C#'])


class TestVoicings(unittest.TestCase):
    def test_voicings_are_subsets_of_chord_tones_and_start_on_root(self):
        names = ['', 'm', '7', 'm7', 'maj7', 'dim', '5']
        for root in range(12):
            for suffix in names:
                c = T.parse_chord(T.NOTE_NAMES_SHARP[root] + suffix)
                v = T.chord_voicing(c)
                pcs = set(m % 12 for m in v['midi'])
                self.assertTrue(pcs <= T.chord_tones(c), (c['raw'], pcs, c['tones']))
                self.assertEqual(v['midi'][0] % 12, root, c['raw'])
                self.assertTrue(all(f is None or 0 <= f <= 16 for f in v['frets']), c['raw'])

    def test_known_open_chords(self):
        self.assertEqual(T.chord_voicing(chord('E'))['frets'], [0, 2, 2, 1, 0, 0])
        self.assertEqual(T.chord_voicing(chord('Am'))['frets'], [None, 0, 2, 2, 1, 0])
        self.assertEqual(T.chord_voicing(chord('D'))['frets'], [None, None, 0, 2, 3, 2])
        self.assertEqual(T.chord_voicing(chord('G'))['frets'], [3, 5, 5, 4, 3, 3])
        self.assertEqual(T.chord_voicing(chord('F'))['frets'], [1, 3, 3, 2, 1, 1])


class TestKeyDetection(unittest.TestCase):
    def analyze(self, text):
        chords, _ = T.parse_progression(text)
        return T.analyze_key(chords)

    def test_am_f_c_g(self):
        k = self.analyze('Am F C G')
        self.assertEqual(k['major_root'], 0)
        self.assertEqual(k['flavor'], 'minor')
        self.assertEqual(k['tonic'], 9)
        self.assertEqual((k['score'], k['total']), (4, 4))

    def test_c_g_am_f_is_major(self):
        k = self.analyze('C G Am F')
        self.assertEqual((k['major_root'], k['flavor']), (0, 'major'))

    def test_tie_is_resolved_by_first_chord(self):
        k = self.analyze('G C')   # подходит и C мажор, и G мажор
        self.assertEqual(k['major_root'], 7)
        k = self.analyze('C G')
        self.assertEqual(k['major_root'], 0)

    def test_power_chords(self):
        k = self.analyze('E5 G5 A5')
        self.assertGreaterEqual(k['confidence'], 0.99)

    def test_seventh_chords(self):
        k = self.analyze('Dm7 G7 Cmaj7')
        self.assertEqual((k['major_root'], k['flavor'], k['score']), (0, 'major', 3))


class TestRomanNumerals(unittest.TestCase):
    def test_major_key(self):
        rn = lambda t: T.roman_numeral(chord(t), 0, False)
        self.assertEqual(rn('C')[0], 'I')
        self.assertEqual(rn('Dm')[0], 'ii')
        self.assertEqual(rn('F')[0], 'IV')
        self.assertEqual(rn('G7')[0], 'V')
        self.assertEqual(rn('Am')[0], 'vi')
        self.assertEqual(rn('Bdim')[0], 'vii°')
        name, in_key, note = rn('Bb')
        self.assertEqual((name, in_key), ('bVII', False))
        self.assertTrue(note)

    def test_minor_key(self):
        rn = lambda t: T.roman_numeral(chord(t), 9, True)
        self.assertEqual(rn('Am')[0], 'i')
        self.assertEqual(rn('Dm')[0], 'iv')
        self.assertEqual(rn('F')[0], 'VI')
        self.assertEqual(rn('G')[0], 'VII')
        name, in_key, note = rn('E7')
        self.assertEqual((name, in_key), ('V', False))
        self.assertIn('гармонический', note)

    def test_power_chord_matches_by_degree(self):
        self.assertEqual(T.roman_numeral(chord('A5'), 4, False)[0], 'IV')


class TestModalRoman(unittest.TestCase):
    def funcs(self, text):
        r = T.analyze_progression(T.parse_progression(text)[0])
        return [(x['func'], x['in_key']) for x in r['rows']]

    def test_dorian_vamp_has_no_foreign_chords(self):
        self.assertEqual(self.funcs('Am D Am D'), [('i', True), ('IV', True)] * 2)

    def test_mixolydian_vamp_has_no_foreign_chords(self):
        self.assertEqual(self.funcs('G F C G'),
                         [('I', True), ('bVII', True), ('IV', True), ('I', True)])

    def test_modal_key_is_reported(self):
        k = T.analyze_key(T.parse_progression('Am D Am D')[0])
        self.assertEqual((k['modal'], k['tonic'], k['minor']), ('dorian', 9, True))
        k = T.analyze_key(T.parse_progression('G F C G')[0])
        self.assertEqual((k['modal'], k['tonic'], k['minor']), ('mixolydian', 7, False))
        self.assertIsNone(T.analyze_key(T.parse_progression('Am F C G')[0])['modal'])

    def test_modal_text_mentions_the_mode(self):
        r = T.analyze_progression(T.parse_progression('Am D Am D')[0])
        text = '\n'.join(T.describe_analysis(r))
        self.assertIn('модальный вамп', text)
        self.assertEqual(r['primary']['scale'], 'dorian')


class TestScaleSuggestions(unittest.TestCase):
    def analyze(self, text):
        chords, _ = T.parse_progression(text)
        return T.analyze_progression(chords)

    def test_minor_progression(self):
        r = self.analyze('Am F C G')
        p = r['primary']
        self.assertEqual((p['root'], p['scale']), (9, 'minor_pentatonic'))
        self.assertEqual([x['func'] for x in r['rows']], ['i', 'VI', 'III', 'VII'])

    def test_major_progression_prefers_major_pentatonic_of_tonic(self):
        r = self.analyze('C G Am F')
        p = r['primary']
        self.assertEqual((p['root'], p['scale']), (0, 'major_pentatonic'))
        self.assertTrue(any(s['scale'] == 'minor_pentatonic' and s['root'] == 9
                            for s in r['suggestions']))

    def test_blues_progression(self):
        r = self.analyze('A7 D7 E7')
        self.assertEqual(r['style'], 'blues')
        self.assertEqual((r['primary']['root'], r['primary']['scale']), (9, 'blues'))

    def test_flat_key_names(self):
        r = self.analyze('F Bb C F')
        self.assertEqual(r['primary']['title'], 'F мажорная пентатоника')
        r = self.analyze('Gm Eb Bb F')
        self.assertEqual(r['key']['tonic'], 7)
        self.assertIn('Bb', ' '.join(T.describe_analysis(r)))
        self.assertNotIn('A#', ' '.join(T.describe_analysis(r)))

    def test_dorian_suggested_for_minor_with_major_iv(self):
        r = self.analyze('Am D Am D')
        self.assertTrue(any(s['scale'] == 'dorian' for s in r['suggestions']))

    def test_mixolydian_suggested_for_bvii(self):
        r = self.analyze('G F C G')
        self.assertTrue(any(s['scale'] == 'mixolydian' for s in r['suggestions']))

    def test_coverage_reports_missing_tones(self):
        r = self.analyze('Am F C G')
        f_row = r['rows'][1]
        self.assertEqual(f_row['missing'], ['F'])
        self.assertIn('нет F', f_row['coverage_text'])
        self.assertTrue(r['rows'][0]['coverage_text'].startswith('✓'))

    def test_seventh_chords_are_covered_by_pentatonic(self):
        r = self.analyze('Am7 Dm7')
        self.assertTrue(r['rows'][0]['coverage_text'].startswith('✓'))   # A C E G ⊂ Am pent

    def test_local_scales(self):
        self.assertEqual(T.local_scale_for_chord(chord('F'))[:2], (5, 'major_pentatonic'))
        self.assertEqual(T.local_scale_for_chord(chord('Dm'))[:2], (2, 'minor_pentatonic'))
        self.assertEqual(T.local_scale_for_chord(chord('G7'))[:2], (7, 'mixolydian'))
        self.assertEqual(T.local_scale_for_chord(chord('Bdim'))[:2], (2, 'minor_pentatonic'))

    def test_describe_analysis_is_text(self):
        r = self.analyze('Em C G D')
        lines = T.describe_analysis(r, bad_tokens=['??'])
        text = '\n'.join(lines)
        self.assertIn('Em, C, G, D', text)
        self.assertIn('??', text)
        self.assertIn('Рекомендуемая гамма', text)

    def test_empty(self):
        self.assertIsNone(T.analyze_progression([]))


if __name__ == '__main__':
    unittest.main()
