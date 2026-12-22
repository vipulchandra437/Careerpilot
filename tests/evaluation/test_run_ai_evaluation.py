import json, os, textwrap
from pathlib import Path
import xml.etree.ElementTree as ET

import importlib.util

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('run_ai_evaluation', ROOT/'tests/evaluation/run_ai_evaluation.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def write_junit(path: Path, tests):
    ts = ET.Element('testsuite', name='pytest', tests=str(len(tests)), failures=str(sum(1 for t in tests if t['status']=='FAIL')), skipped=str(sum(1 for t in tests if t['status']=='SKIPPED')), errors='0')
    for t in tests:
        tc = ET.SubElement(ts, 'testcase', classname=t.get('classname','x'), name=t['name'], file=t.get('file','backend/tests/x.py'), time='0.01')
        if t['status']=='FAIL':
            ET.SubElement(tc,'failure', message='boom').text='boom'
        if t['status']=='SKIPPED':
            ET.SubElement(tc,'skipped', message='skip').text='skip'
    ET.ElementTree(ts).write(path, encoding='utf-8', xml_declaration=True)


def make_registry(cases):
    return {'version':1,'cases':cases}


def base_case(case_id, backend=None, frontend=None, limitations=None):
    return {
        'case_id':case_id,'feature':'f','required_behavior':'r','required_subcases':[],
        'code_paths':[],'backend_tests':backend or [],'frontend_tests':frontend or [],
        'expected_assertions':[],'provider_simulation':'mock','db_evidence':'none',
        'known_limitations':limitations or [],'execution_status':'NOT_EXECUTED','acceptance_status':'UNVERIFIED'
    }


def test_load_registry_rejects_duplicate_ids(tmp_path):
    reg = make_registry([base_case(f'E{i:02d}') for i in range(1,21)])
    reg['cases'][1]['case_id']='E01'
    p=tmp_path/'r.json'; p.write_text(json.dumps(reg))
    try:
        mod.load_registry(p)
        assert False, 'expected error'
    except ValueError as e:
        assert 'duplicate' in str(e)


def test_load_registry_requires_all_20(tmp_path):
    reg = make_registry([base_case(f'E{i:02d}') for i in range(1,20)])
    p=tmp_path/'r.json'; p.write_text(json.dumps(reg))
    try:
        mod.load_registry(p); assert False
    except ValueError as e:
        assert 'exactly' in str(e)


def test_parse_junit_detects_failure_and_skip(tmp_path):
    p=tmp_path/'j.xml'
    write_junit(p,[{'name':'a','status':'PASS'},{'name':'b','status':'FAIL'},{'name':'c','status':'SKIPPED'}])
    parsed=mod.parse_junit(p)
    assert parsed['summary']=={'tests':3,'passed':1,'failed':1,'skipped':1}


def test_parse_junit_invalid_file(tmp_path):
    p=tmp_path/'j.xml'; p.write_text('not xml')
    parsed=mod.parse_junit(p)
    assert parsed['error']


def test_map_case_missing_backend_test():
    case=base_case('E01', backend=['backend/tests/test_x.py::test_missing'])
    mapped=mod.map_case(case, [], [])
    assert mapped['execution_status']=='NOT_EXECUTED'
    assert mapped['acceptance_status']=='UNVERIFIED'
    assert mapped['missing_tests']


def test_map_case_failed_backend_test():
    case=base_case('E01', backend=['backend/tests/test_x.py::test_a'])
    tests=[{'name':'test_a','classname':'backend.tests.test_x','file':'backend/tests/test_x.py','time':0.1,'status':'FAIL','message':'boom'}]
    mapped=mod.map_case(case, tests, [])
    assert mapped['execution_status']=='FAIL'
    assert mapped['acceptance_status']=='FAILED'


def test_map_case_skipped_is_blocked():
    case=base_case('E01', backend=['backend/tests/test_x.py::test_a'])
    tests=[{'name':'test_a','classname':'backend.tests.test_x','file':'backend/tests/test_x.py','time':0.1,'status':'SKIPPED','message':'skip'}]
    mapped=mod.map_case(case, tests, [])
    assert mapped['execution_status']=='BLOCKED'
    assert mapped['acceptance_status']=='UNVERIFIED'


def test_map_case_green_with_limitations_is_partial():
    case=base_case('E17', backend=['backend/tests/test_x.py::test_a'], limitations=['no real timeout proof'])
    tests=[{'name':'test_a','classname':'backend.tests.test_x','file':'backend/tests/test_x.py','time':0.1,'status':'PASS','message':''}]
    mapped=mod.map_case(case, tests, [])
    assert mapped['execution_status']=='PASS'
    assert mapped['acceptance_status']=='PARTIAL'


def test_map_case_green_no_limitations_verified():
    case=base_case('E04', backend=['backend/tests/test_x.py::test_a'])
    tests=[{'name':'test_a','classname':'backend.tests.test_x','file':'backend/tests/test_x.py','time':0.1,'status':'PASS','message':''}]
    mapped=mod.map_case(case, tests, [])
    assert mapped['execution_status']=='PASS'
    assert mapped['acceptance_status']=='VERIFIED'


def test_map_case_frontend_suite_match():
    case=base_case('E15', frontend=['lib/interview/voice-turn.eval.test.ts::E15 voice question generation fallback (real route)'])
    ftests=[
        {'name':'E15A valid provider response','classname':'lib/interview/voice-turn.eval.test.ts','file':'lib/interview/voice-turn.eval.test.ts','time':0.1,'status':'PASS','message':''},
        {'name':'E15B provider unavailable falls back','classname':'lib/interview/voice-turn.eval.test.ts','file':'lib/interview/voice-turn.eval.test.ts','time':0.1,'status':'PASS','message':''},
    ]
    mapped=mod.map_case(case, [], ftests)
    assert mapped['execution_status']=='PASS'
    assert mapped['mapped_tests'][0]['count']==2


def test_main_returns_nonzero_on_missing_test(tmp_path, monkeypatch):
    # build fake registry and junit missing a required test
    cases=[base_case(f'E{i:02d}') for i in range(1,21)]
    cases[0]=base_case('E01', backend=['backend/tests/test_x.py::test_missing'])
    reg={'version':1,'cases':cases}
    reg_p=tmp_path/'reg.json'; reg_p.write_text(json.dumps(reg))
    junit=tmp_path/'backend.xml'
    write_junit(junit,[{'name':'test_other','classname':'backend.tests.test_x','file':'backend/tests/test_x.py','status':'PASS'}])
    # fake runner by calling internal pieces via main with skip-frontend and precreated backend junit by monkeypatching run_cmd
    def fake_run_cmd(cmd,cwd,timeout=1800):
        # create empty frontend/backend outputs as needed
        return {'command':cmd,'cwd':str(cwd),'exit_code':0,'duration_seconds':0.1,'stdout':'','stderr':''}
    monkeypatch.setattr(mod,'run_cmd', fake_run_cmd)
    # place the expected junit where main will look: out_dir/runid-backend-junit.xml
    out=tmp_path/'out'
    run_id='r1'
    (out).mkdir()
    write_junit(out/f'{run_id}-backend-junit.xml',[{'name':'test_other','classname':'backend.tests.test_x','file':'backend/tests/test_x.py','status':'PASS'}])
    write_junit(out/f'{run_id}-frontend-junit.xml',[])
    rc=mod.main(['--registry',str(reg_p),'--out-dir',str(out),'--run-id',run_id])
    assert rc==1
    report=json.loads((out/f'{run_id}-report.json').read_text())
    assert report['summary']['execution_not_executed']>=1
