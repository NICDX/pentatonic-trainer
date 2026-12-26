# -*- coding: utf-8 -*-
"""Запоминание настроек между запусками (JSON в домашней папке пользователя)."""

import json
import os

from .audio import RHYTHMS
from .theory import PATTERNS, POSITION_LABELS, SCALES

TEMPO_CHOICES = ('Медленно', 'Средне', 'Быстро')
BEAT_CHOICES = (2, 4, 8)

DEFAULTS = {
    'root': 9,
    'scale': 'minor_pentatonic',
    'position': 'Позиция 1',
    'label_mode': 'notes',
    'sound': True,
    'tempo': 'Средне',
    'pattern': 'updown',
    'progression': 'Am F C G',
    'bpm': 90,
    'rhythm': 'quarter',
    'beats': 4,
    'click': True,
    'follow': True,
    'scale_mode': 'global',
}

_VALIDATORS = {
    'root': lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 11,
    'scale': lambda v: v in SCALES,
    'position': lambda v: v in POSITION_LABELS,
    'label_mode': lambda v: v in ('notes', 'degrees'),
    'sound': lambda v: isinstance(v, bool),
    'tempo': lambda v: v in TEMPO_CHOICES,
    'pattern': lambda v: v in [k for k, _ in PATTERNS],
    'progression': lambda v: isinstance(v, str) and len(v) <= 300,
    'bpm': lambda v: isinstance(v, int) and not isinstance(v, bool) and 40 <= v <= 220,
    'rhythm': lambda v: v in [k for k, _ in RHYTHMS],
    'beats': lambda v: v in BEAT_CHOICES and not isinstance(v, bool),
    'click': lambda v: isinstance(v, bool),
    'follow': lambda v: isinstance(v, bool),
    'scale_mode': lambda v: v in ('global', 'chord'),
}


def default_path():
    return os.path.join(os.path.expanduser('~'), '.pentatonic_trainer.json')


def validate(data):
    """Берёт из data только корректные значения, остальное — значения по умолчанию."""
    result = dict(DEFAULTS)
    if isinstance(data, dict):
        for key, check in _VALIDATORS.items():
            if key in data:
                try:
                    if check(data[key]):
                        result[key] = data[key]
                except Exception:
                    pass
    return result


def load_settings(path=None):
    path = path or default_path()
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            return validate(json.load(fh))
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save_settings(data, path=None):
    path = path or default_path()
    try:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(validate(data), fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except OSError:
        return False
