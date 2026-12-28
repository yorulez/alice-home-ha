"""Exercise production migration against an in-memory HA registry interface."""
import ast
import __future__
from pathlib import Path
from types import SimpleNamespace


def test_migration_moves_entities_before_deleting_wrappers_and_is_idempotent():
    own = 'alice-entry'
    foreign = 'other-entry'
    entries = {
        'switch.temp': SimpleNamespace(entity_id='switch.temp', config_entry_id=own, platform='alice_home', unique_id='temp_exposure', device_id='old-temp'),
        'switch.humidity': SimpleNamespace(entity_id='switch.humidity', config_entry_id=own, platform='alice_home', unique_id='humidity_exposure', device_id='old-humidity'),
        'switch.recursive': SimpleNamespace(entity_id='switch.recursive', config_entry_id=own, platform='alice_home', unique_id='recursive_exposure', device_id='old-recursive'),
        'sensor.source': SimpleNamespace(entity_id='sensor.source', config_entry_id=foreign, platform='mqtt', unique_id='source', device_id='physical'),
    }
    class Devices:
        def __init__(self):
            self.entries = {key:SimpleNamespace(id=key, identifiers={('alice_home', identifier)}, config_entries={own})
                            for key,identifier in [('old-temp','temp'),('old-humidity','humidity'),('old-recursive','recursive')]}
            self.entries['physical'] = SimpleNamespace(id='physical', identifiers={('mqtt','source')},config_entries={foreign})
        def async_get(self, key): return self.entries.get(key)
        def async_get_or_create(self, **kw):
            for d in self.entries.values():
                if d.identifiers == kw['identifiers']: return d
            key='group-'+str(len(self.entries))
            d=SimpleNamespace(id=key,identifiers=kw['identifiers'],config_entries={kw['config_entry_id']})
            self.entries[key]=d
            return d
        def async_remove_device(self,key):
            assert all(e.device_id != key for e in entries.values()), 'removed before migration'
            del self.entries[key]
    class Entities:
        entities=entries
        def async_update_entity(self,key,**kw):
            for k,v in kw.items(): setattr(entries[key],k,v)
        def async_remove(self,key): del entries[key]
    devices,entities=Devices(),Entities()
    namespace={'DOMAIN':'alice_home', 'CONF_GO2RTC_HTTP_URL':'go2rtc_http_url', 'CONF_GO2RTC_RTSP_URL':'go2rtc_rtsp_url',
               'er':SimpleNamespace(async_get=lambda hass:entities),
               'dr':SimpleNamespace(async_get=lambda hass:devices,async_entries_for_config_entry=lambda r,e:[d for d in r.entries.values() if e in d.config_entries])}
    path=Path(__file__).parents[1]/'custom_components/alice_home/__init__.py'
    tree=ast.parse(path.read_text())
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in {'_sync_registry','_cleanup_stale_entities','_cleanup_stale_devices'}]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec',flags=__future__.annotations.compiler_flag),namespace)
    coordinator=SimpleNamespace(data={'temp':{'source_id':'home_assistant'},'humidity':{'source_id':'home_assistant'}},
                                groups={'physical-group':{'name':'Климат','source_id':'home_assistant','members':['temp','humidity']}})
    sync=namespace['_sync_registry']; entry=SimpleNamespace(entry_id=own,data={})
    sync(None,entry,coordinator)
    assert set(entries)=={'switch.temp','switch.humidity','sensor.source'}
    assert entries['switch.temp'].device_id == entries['switch.humidity'].device_id
    assert entries['switch.temp'].unique_id == 'temp_exposure'
    assert entries['sensor.source'].device_id == 'physical'
    before=set(devices.entries)
    sync(None,entry,coordinator)
    assert set(devices.entries)==before
    assert len(devices.entries)==2
