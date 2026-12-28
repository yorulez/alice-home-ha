"""Regression: unavailable/restored controls must never become source devices."""
import importlib.util
from pathlib import Path

import pytest

path = Path(__file__).parents[1] / 'custom_components/alice_home/entity_filter.py'
spec = importlib.util.spec_from_file_location('alice_entity_filter', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
is_internal_entity = module.is_internal_entity


@pytest.mark.parametrize('attributes', [{}, {'friendly_name': 'Renamed'}, {'restored': True}])
def test_registry_excludes_controls_without_runtime_marker(attributes):
    assert is_internal_entity('switch.renamed', attributes, 'alice_home')


@pytest.mark.parametrize('depth', [1, 2, 10])
def test_orphaned_recursive_controls_are_excluded(depth):
    name = 'датчик климата Температура' + ' Публиковать в Алисе' * depth
    assert is_internal_entity('switch.old_control', {'friendly_name': name})


def test_other_integration_can_use_same_display_name():
    assert not is_internal_entity('switch.real', {'friendly_name': 'Публиковать в Алисе'}, 'mqtt')


@pytest.mark.parametrize('entity_id,attributes,platform', [
    ('sensor.temperature', {'device_class': 'temperature'}, 'mqtt'),
    ('light.lamp', {}, 'mqtt'),
    ('switch.socket', {}, None),
])
def test_real_devices_are_preserved(entity_id, attributes, platform):
    assert not is_internal_entity(entity_id, attributes, platform)


@pytest.mark.parametrize('attributes', [
    {'alice_home_control': True}, {'alice_home_device_id': 'camera'}, {'integration': 'alice_home'},
])
def test_explicit_control_markers(attributes):
    assert is_internal_entity('switch.renamed', attributes)
