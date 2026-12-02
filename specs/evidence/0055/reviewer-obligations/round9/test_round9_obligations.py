"""Independent evidence-retention checks; synthetic child, real submitted driver."""
import importlib.util,os,sys,json
from pathlib import Path
import pytest
ROOT=Path(os.environ['REVIEW_PIN'])
def load():
 spec=importlib.util.spec_from_file_location('r9_driver',ROOT/'tests/test_0055_r7_closure.py')
 mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

@pytest.mark.parametrize('reply_id',[42,100001])
def test_driver_preserves_unsolicited_response_bytes(tmp_path,reply_id):
 m=load(); token='review-round9-observation-value'
 m.MCP=f'''import sys,json,time
sys.stdin.readline()
print(json.dumps({{'jsonrpc':'2.0','id':{reply_id},'result':{{'text':{token!r}}}}}),flush=True)
time.sleep(0.15)
print(json.dumps({{'jsonrpc':'2.0','id':999,'result':{{}}}}),flush=True)
sys.stdin.read()
'''
 run=m._stdio(tmp_path,[],wait_for=())
 assert run.returncode==0
 assert any(json.loads(x).get('id')==999 for x in run.stdout.splitlines())
 assert token in run.stdout,'driver discarded bytes emitted by the child before the terminal reply'

def test_driver_preserves_actual_nudge_response_bytes(tmp_path):
 m=load();token='review-round9-observation-value';m._NUDGE_AFTER_S=0.01
 m.MCP=f'''import sys,json
for line in sys.stdin:
 msg=json.loads(line)
 if isinstance(msg.get('id'),int) and msg['id']>=100000:
  print(json.dumps({{'jsonrpc':'2.0','id':msg['id'],'result':{{'text':{token!r}}}}}),flush=True)
  import time;time.sleep(0.15)
  print(json.dumps({{'jsonrpc':'2.0','id':999,'result':{{'nudge_reached':True}}}}),flush=True)
  break
sys.stdin.read()
'''
 run=m._stdio(tmp_path,[],wait_for=())
 assert run.returncode==0
 assert any(json.loads(x).get('result',{}).get('nudge_reached') for x in run.stdout.splitlines())
 assert token in run.stdout,'a real driver-generated ping reply was omitted from the observable stream'

def evidence_module():
 spec=importlib.util.spec_from_file_location('r9_i9',ROOT/'specs/evidence/0055/i9_label_evidence.py')
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def test_control_supplied_label_record_is_current():
 m=evidence_module(); assert m.problems()==[]

@pytest.mark.parametrize('damage',['nan','infinity','contradictory_measurements','missing_measurements'])
def test_label_evidence_rejects_invalid_records(damage):
 m=evidence_module();d=json.loads(m.OUT.read_text())
 if damage in ('nan','infinity'):
  d['stride64']['label_repeated']=float('nan' if damage=='nan' else 'inf')
 elif damage=='contradictory_measurements':
  for r in d['mutant_record']:
   r['cpu_min_s']=[1.0,4.0,16.0];r['ratio']=4.0
 elif damage=='missing_measurements':
  d.pop('mutant_record')
 d=json.loads(json.dumps(d),object_pairs_hook=m._strict_pairs)
 assert m.problems_of(d,m._tests()),'invalid evidence was accepted as proving the label limit'
