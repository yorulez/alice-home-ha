import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location('options_groups',Path(__file__).parents[1]/'custom_components/alice_home/options_groups.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


def test_sections_keep_unsubmitted_devices_and_do_not_publish_new_members():
    devices={'t':{'name':'T','exposed':True},'h':{'name':'H','exposed':False}}
    groups={'physical':{'name':'Климат','members':['t','h'],'controls':{'t':{'translation_key':'temperature'},'h':{'translation_key':'humidity'}}}}
    sections=m.publication_sections(groups,devices)
    assert sections[0]['key']=='Климат — передаётся 1 из 2'
    assert sections[0]['selected']==['t']
    devices['new']={'name':'new','exposed':True}
    assert m.publication_changes(sections,{},devices)=={}
    assert m.publication_changes(sections,{sections[0]['key']:{sections[0]['field']:['t','h']}},devices)=={'h':True}
    assert m.publication_changes(sections,{sections[0]['key']:{sections[0]['field']:[]}},devices)=={'t':False}
