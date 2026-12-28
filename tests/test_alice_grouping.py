import asyncio
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

ROOT = Path(__file__).parents[1] / 'custom_components/alice_home'
spec = importlib.util.spec_from_file_location('alice_grouping', ROOT / 'grouping.py')
grouping = importlib.util.module_from_spec(spec)
spec.loader.exec_module(grouping)


def device(native_id, name, exposed=False, source='home_assistant', kind=None):
    return {'native_id': native_id, 'name': name, 'source_id': source, 'exposed': exposed,
            'properties': [{'parameters': {'instance': kind}}] if kind else []}


def fixture_devices():
    data = {'temp': device('sensor.temp', 'Климат Температура', True, kind='temperature'),
            'humidity': device('sensor.humidity', 'Климат Влажность', kind='humidity'),
            'other': device('sensor.other', 'Климат Температура', True, kind='temperature'),
            'cam': device('home_zal', 'Камера', True, source='go2rtc')}
    sources = {'sensor.temp': {'device_id':'physical1','device_name':'Климат'},
               'sensor.humidity': {'device_id':'physical1','device_name':'Климат'},
               'sensor.other': {'device_id':'physical2','device_name':'Климат'}}
    return data, sources


def test_group_by_physical_registry_not_matching_name():
    data, sources = fixture_devices()
    groups, membership = grouping.group_devices(data, sources, 'entry1')
    assert len(groups) == 3
    assert membership['temp'] == membership['humidity'] != membership['other']
    assert membership['cam'] == 'cam'
    climate = groups[membership['temp']]
    assert set(climate['members']) == {'temp', 'humidity'}
    assert climate['controls']['temp']['translation_key'] == 'temperature'
    assert climate['controls']['humidity']['translation_key'] == 'humidity'
    assert data['temp']['exposed'] is True and data['humidity']['exposed'] is False


def test_group_identity_survives_rename_and_is_separate_per_connection():
    data, sources = fixture_devices()
    before = grouping.group_devices(data, sources, 'entry1')[1]
    sources['sensor.temp']['device_name'] = 'Новое имя'
    data['temp']['name'] = 'Переименован'
    assert grouping.group_devices(data, sources, 'entry1')[1] == before
    assert grouping.group_devices(data, sources, 'entry2')[1]['temp'] != before['temp']


def test_missing_registry_does_not_merge_unrelated_entities():
    data, _ = fixture_devices()
    groups, membership = grouping.group_devices(data, {}, 'entry1')
    assert len(groups) == len(data)
    assert membership == {k:k for k in data}


def test_duplicate_metrics_have_distinct_controls():
    data = {'a':device('sensor.a','Temperature',kind='temperature'),
            'b':device('sensor.b','Temperature',kind='temperature')}
    sources = {d['native_id']:{'device_id':'p','device_name':'Room'} for d in data.values()}
    groups, _ = grouping.group_devices(data, sources, 'entry1')
    controls = next(iter(groups.values()))['controls']
    assert controls['a']['name'] != controls['b']['name']
    assert all(c['translation_key'] is None for c in controls.values())


def test_master_state_represents_all_not_any():
    data, _ = fixture_devices()
    assert not grouping.all_exposed(['temp','humidity'], data)
    assert grouping.all_exposed(['temp'],data)
    assert not grouping.all_exposed([],data)
    data['humidity']['exposed'] = True
    assert grouping.all_exposed(['temp','humidity'], data)


def load_exposure_method():
    # Execute the production method without importing the Home Assistant runtime.
    import ast
    tree = ast.parse((ROOT / 'coordinator.py').read_text())
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef))
    method = next(n for n in cls.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'async_set_exposure')
    namespace = {}
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(ROOT/'coordinator.py'), 'exec'), namespace)
    return namespace['async_set_exposure']


@pytest.mark.asyncio
async def test_bulk_exposure_is_scoped_and_refreshes_after_failure():
    data, _ = fixture_devices()
    client = SimpleNamespace(set_exposed=AsyncMock())
    coordinator = SimpleNamespace(data=data, client=client, _exposure_lock=asyncio.Lock(), async_request_refresh=AsyncMock())
    apply = load_exposure_method()
    await apply(coordinator, ['temp','humidity'], True)
    client.set_exposed.assert_awaited_once_with('humidity',True)
    coordinator.async_request_refresh.assert_awaited_once()
    client.set_exposed.reset_mock()
    client.set_exposed.side_effect = RuntimeError('server unavailable')
    with pytest.raises(RuntimeError):
        await apply(coordinator, ['temp','humidity'], False)
    client.set_exposed.assert_awaited_once_with('temp',False)
    assert coordinator.async_request_refresh.await_count == 2
