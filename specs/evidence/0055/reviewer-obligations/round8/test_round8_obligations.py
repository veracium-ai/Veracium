import subprocess, sys, os
import pytest

@pytest.mark.parametrize('entry',['cli','mcp_server'])
def test_hook_installation_failure_is_withheld(entry):
    program=f'''import builtins
from veracium import {entry} as entry
original=builtins.__import__
def importing(name,*a,**kw):
    if name == 'threading':
        print('INSTALL-FAULT',flush=True)
        raise RuntimeError('review-r8-plain-sentinel')
    return original(name,*a,**kw)
builtins.__import__=importing
entry.main(['--help'])
'''
    program="import os\n"+program.replace("'review-r8-plain-sentinel'", "os.environ['R8_SENTINEL']")
    r=subprocess.run([sys.executable,'-c',program],capture_output=True,text=True,env={**os.environ,'R8_SENTINEL':'review-r8-plain-sentinel'})
    assert ('INSTALL-FAULT' if 'INSTALL-FAULT' in program else 'BODY-REACHED') in r.stdout
    assert r.returncode != 0
    assert 'review-r8-plain-sentinel' not in r.stderr

@pytest.mark.parametrize('entry',['cli','mcp_server'])
def test_formatter_termination_is_withheld(entry):
    program=f'''from veracium import {entry} as entry
class Broken(Exception):
    def __str__(self): raise SystemExit('review-r8-plain-sentinel')
def body(argv):
    print('BODY-REACHED',flush=True)
    raise Broken('ordinary')
entry._main=body
entry.main([])
'''
    program="import os\n"+program.replace("'review-r8-plain-sentinel'", "os.environ['R8_SENTINEL']")
    r=subprocess.run([sys.executable,'-c',program],capture_output=True,text=True,env={**os.environ,'R8_SENTINEL':'review-r8-plain-sentinel'})
    assert ('INSTALL-FAULT' if 'INSTALL-FAULT' in program else 'BODY-REACHED') in r.stdout
    assert r.returncode != 0
    assert 'review-r8-plain-sentinel' not in r.stderr

@pytest.mark.parametrize('entry',['cli','mcp_server'])
def test_control_installation_inside_boundary_withholds(entry):
    program=f'''import builtins, inspect
from veracium import {entry} as entry, credentials as C
source=inspect.getsource(C.run_entry)
old='    install_outward_hooks()\\n    try:\\n'
new='    try:\\n        install_outward_hooks()\\n'
assert source.count(old)==1
namespace=dict(C.__dict__)
exec(source.replace(old,new),namespace)
C.run_entry=namespace['run_entry']
original=builtins.__import__
def importing(name,*a,**kw):
    if name == 'threading':
        print('INSTALL-FAULT',flush=True)
        raise RuntimeError('review-r8-plain-sentinel')
    return original(name,*a,**kw)
builtins.__import__=importing
entry.main(['--help'])
'''
    program="import os\n"+program.replace("'review-r8-plain-sentinel'", "os.environ['R8_SENTINEL']")
    r=subprocess.run([sys.executable,'-c',program],capture_output=True,text=True,env={**os.environ,'R8_SENTINEL':'review-r8-plain-sentinel'})
    assert ('INSTALL-FAULT' if 'INSTALL-FAULT' in program else 'BODY-REACHED') in r.stdout
    assert r.returncode != 0
    assert 'withheld' in r.stderr
    assert 'review-r8-plain-sentinel' not in r.stderr
