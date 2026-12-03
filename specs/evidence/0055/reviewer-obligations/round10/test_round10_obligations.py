"""Independent round-10 evidence checks. All changed inputs live under pytest temporary directories."""
from pathlib import Path
import copy, hashlib, importlib.util, json, os, shlex, subprocess, sys
import xml.etree.ElementTree as ET
import pytest
SOURCE=Path(os.environ['REVIEW_PIN'])
PACKAGE=Path(os.environ['REVIEW_PACKAGE'])
PIN='84cfebb22267fac6c5ddc05f51d2c4b64be19f63'

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

@pytest.mark.parametrize('damage',['control','missing_case','duplicate_case','wrong_sizes','negative_wall'])
def test_ci_measurement_rows_are_complete_and_valid(tmp_path,damage):
    original=PACKAGE/'build/i9-named-runner/floor-3'
    root=ET.parse(original/'junit.xml');prop=next(p for p in root.iter('property') if p.get('name')=='veracium_0055_i9')
    record=json.loads(prop.get('value'))
    if damage=='missing_case':record['cases']=[r for r in record['cases'] if r['case']!='label_repeated']
    if damage=='duplicate_case':record['cases'].append(copy.deepcopy(record['cases'][0]))
    if damage=='wrong_sizes':record['cases'][0]['sizes_bytes']=[1,2,3]
    if damage=='negative_wall':record['cases'][0]['median_s']=[-1,-1,-1]
    prop.set('value',json.dumps(record));root.write(tmp_path/'junit.xml',encoding='utf-8',xml_declaration=True)
    old=hashlib.sha256((original/'junit.xml').read_bytes()).hexdigest();new=hashlib.sha256((tmp_path/'junit.xml').read_bytes()).hexdigest()
    manifest=(original/'manifest.json').read_text();assert old in manifest
    (tmp_path/'manifest.json').write_text(manifest.replace(old,new))
    run=subprocess.run([sys.executable,'-I','-B',str(PACKAGE/'build/i9-named-runner/i9_from_ci.py'),PIN,str(tmp_path)],text=True,capture_output=True)
    if damage=='control':assert run.returncode==0,run.stdout+run.stderr
    else:assert run.returncode!=0, f'{damage} accepted by the actual checker:\n{run.stdout}'

NONE_KEYS=[r['key'] for r in json.loads((SOURCE/'specs/evidence/0055/branch-witnesses.json').read_text())['rows'] if r['inventory']=='return-census' and any('[' in w and not w.endswith(']') for w in r['witnesses'])]
@pytest.mark.parametrize('key',NONE_KEYS)
def test_branch_index_commands_select_live_witnesses(key):
    d=json.loads((SOURCE/'specs/evidence/0055/branch-witnesses.json').read_text())
    row=next(r for r in d['rows'] if r['inventory']=='return-census' and r['key']==key)
    argv=shlex.split(row['command']);assert argv[:4]==['python','-m','pytest','-q']
    run=subprocess.run([sys.executable,*argv[1:],'--collect-only','-p','no:randomly','-p','no:cacheprovider'],cwd=SOURCE,text=True,capture_output=True)
    assert run.returncode==0, f'published command does not select a test: {row["command"]}\n{run.stdout}{run.stderr}'

def test_branch_index_control_complete_function_selects_tests():
    node='tests/test_0055_r5_closure.py::test_a_none_return_carries_no_stored_shape'
    run=subprocess.run([sys.executable,'-m','pytest','-q','--collect-only','-p','no:randomly','-p','no:cacheprovider',node],cwd=SOURCE,text=True,capture_output=True)
    assert run.returncode==0 and 'tests collected' in run.stdout,run.stdout+run.stderr

@pytest.mark.parametrize('exit_status',[0,3])
def test_shift_lane_refuses_unsuccessful_test_process(tmp_path,monkeypatch,exit_status):
    lane=module('r10_lane',SOURCE/'.github/shifted_clock.py')
    root=tmp_path/'tree';(root/'tests').mkdir(parents=True);out=tmp_path/'out';out.mkdir()
    (root/'tests/test_first.py').write_text('def test_first():\n    assert True\n')
    (root/'tests/test_second.py').write_text('def test_second():\n    assert True\n')
    (root/'conftest.py').write_text(f'def pytest_sessionfinish(session, exitstatus):\n    session.exitstatus={exit_status}\n')
    monkeypatch.setattr(lane,'ROOT',root);monkeypatch.setattr(lane,'seam_files',lambda:['tests/test_second.py'])
    real_run=subprocess.run;observed=[]
    def observe(*a,**kw):
        r=real_run(*a,**kw);observed.append(r.returncode);return r
    monkeypatch.setattr(lane.subprocess,'run',observe)
    # This tests the process-result controller, not the clock shim. No external library or server is used.
    failed=lane.run_suite('', '+30d',out,'1')
    assert observed==[exit_status,exit_status],(observed,(out/'p1.out').read_text(),(out/'p2.out').read_text())
    verdict=lane.judge(failed,{})
    if exit_status==0:assert verdict['green']
    else:assert not verdict['green'],f'two actual pytest processes exited {exit_status}, yet verdict is {verdict}'
