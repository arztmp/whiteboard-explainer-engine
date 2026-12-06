from copy import deepcopy
from pathlib import Path

import pytest
from PIL import Image

from engine.backgrounds import MODES, compile_backgrounds
from engine.camera import compile_camera
from engine.canvas import compile_canvas
from engine.formula_write import compile_formula
from engine.hand import apply_hand_plan
from engine.integration import compile_mixed
from engine.layout import compile_layout
from engine.scene_validator import validate

SCHEMA = Path(__file__).resolve().parents[1] / 'engine' / 'Motor_Schema.json'


def plan(**fields):
    return dict(style='B', width=1920, height=1080, fps=30, duration=20, scenes=[
        dict(id='s', start=0, end=20, elements=[], **fields)
    ])


@pytest.fixture
def public(tmp_path):
    assets = tmp_path / 'motor-assets'
    assets.mkdir()
    for name, size in [('El.png', (941, 1672)), ('Kalem_El.png', (1024, 1536))]:
        Image.new('RGBA', size).save(assets / name)
    Image.new('RGB', (16, 9)).save(tmp_path / 'background.png')
    return tmp_path


def test_adjacent_focus_intervals_preserve_hold():
    timeline = plan(canvas_mode='global', subscenes=[
        dict(id='a', position=[0, 0, 500, 500], focus=[1, 3]),
        dict(id='b', position=[600, 0, 500, 500], focus=[3, 5]),
    ])
    compile_canvas(timeline)
    compile_layout(timeline)
    compile_camera(timeline)
    keys = timeline['scenes'][0]['camera']
    assert [key['x'] for key in keys] == [250, 250, 850, 850]
    assert keys[1]['at'] < keys[2]['at'] == 3


def test_hand_calibration_updates_root_once_and_preserves_legacy_scene(public):
    timeline = plan(penTravel={'scale': .42})
    current = timeline['scenes'][0]
    legacy = dict(id='legacy', penTravel={'scale': 1})
    timeline['scenes'].append(legacy)
    for _ in range(2):
        apply_hand_plan(timeline, public, scenes=[current])
    assert timeline['hand']['tip'] == {'x': 215, 'y': 48}
    assert timeline['carryHand']['tip'] == {'x': 470, 'y': 180}
    assert timeline['carryHand']['scale'] == .76
    assert current['penTravel']['scale'] == 1
    assert legacy['penTravel'] == {'scale': 1}


def test_fallback_only_has_no_pen_travel(tmp_path):
    from engine.marker_styles import MarkerStyle
    # Return the same fade placeholder shape, independent of system fonts.
    from engine.stroke_plan import polyline
    route = polyline([(0, 0), (10, 0)], 2)
    def fallback(self, *_):
        return ('Ж', '<svg/>', (0, 0, 10, 10), [route]), 10
    from unittest.mock import patch
    with patch.object(MarkerStyle, '_fallback', fallback):
        row = dict(content='Ж', x=200, baseline=200, size=48, offset=1, duration=3)
        legacy = plan(formulas={'rows': [row]})
        mixed = plan(penTasks=[dict(row, kind='formula')])
        compile_formula(legacy, tmp_path / 'plan.json', tmp_path)
        compile_mixed(mixed, tmp_path / 'plan.json', tmp_path, None, tmp_path)
    for timeline in (legacy, mixed):
        scene = timeline['scenes'][0]
        assert [e['type'] for e in scene['elements']] == ['image']
        assert 'penTravel' not in scene


def test_mixed_and_legacy_share_zero_length_rule(tmp_path):
    item = dict(kind='line', points=[[1, 1], [1, 1]])
    mixed = plan(penTasks=[item])
    legacy = plan(drawing={'items': [dict(item, duration=1)]})
    for timeline in (mixed, legacy):
        assert any('Zero length drawing' in issue['message'] for issue in validate(timeline, SCHEMA))
    with pytest.raises(ValueError, match='Zero length drawing'):
        compile_mixed(mixed, tmp_path / 'plan.json', tmp_path, None, tmp_path)


@pytest.mark.parametrize('mode', MODES)
def test_background_screen_layer_keeps_original_entry(public, mode):
    timeline = plan(backgroundSpec=dict(effect=mode, src='/background.png'))
    compile_backgrounds(timeline, public, 'test')
    e, = timeline['scenes'][0]['elements']
    assert e['screenFixed'] is True
    assert (e['w'], e['h'], e['fitImage'], e['role']) == (1920, 1080, 'cover', 'background')
    if mode.startswith('BG_HAND'):
        assert e['carry']['target'] == {'x': 960, 'y': 540}
        assert e['carry']['handScale'] == .76
        assert e['carry']['mode'] == 'drag'
    else:
        assert e['enter'] == ('fade' if mode=='BG_FADE_IN' else 'none')


def test_malformed_carry_reports_error_and_preserves_input():
    timeline = plan()
    timeline['scenes'][0]['elements'] = [
        dict(id='i', type='image', x=10, y=10, w=10, src='a.png', carry={'start': 1})
    ]
    snapshot = deepcopy(timeline)
    issues = validate(timeline, SCHEMA)
    assert any('Carry requires' in issue['message'] and issue['where']=='scene:s.i' for issue in issues)
    assert timeline == snapshot


def test_background_carry_against_compiled_pen_window(public):
    timeline = plan(backgroundSpec=dict(effect='BG_HAND_LEFT', src='/background.png'),
                    penTravel={'start': .5, 'end': 2})
    compile_backgrounds(timeline, public, 'test')
    apply_hand_plan(timeline, public)
    assert any('Carry and pen travel intervals overlap' in issue['message']
               for issue in validate(timeline, SCHEMA, compiled=True))


@pytest.mark.parametrize(('fields','message'), [
    (dict(backgroundSpec=dict(effect='BG_HAND_LEFT',src='/b.png',duration=.1)), 'at least 1.5'),
    (dict(formulas={'rows':[dict(content=['bad','x'],x=300,baseline=300,size=30,offset=1,duration=3)]}), 'Unknown formula node'),
    (dict(penTasks=[dict(kind='write',content='A',x=100,baseline=100,size=30,audioAnchor={'word':0}),dict(kind='formula',content='x',x=200,baseline=100,size=30,audioAnchor={'word':0})]), 'increasing times'),
    (dict(), 'requires src and positive w'),
])
def test_preflight_has_actionable_errors(fields, message):
    timeline = plan(**fields)
    if not fields:
        timeline['scenes'][0]['elements'] = [dict(id='i', type='image', x=0, y=0, src='a.png')]
    assert any(message in issue['message'] for issue in validate(timeline, SCHEMA, words=[dict(word='a',start=3,end=4)]))
