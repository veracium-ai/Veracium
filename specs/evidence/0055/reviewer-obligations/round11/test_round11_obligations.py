"""Independent evidence checks; only temporary copies are changed.

REVIEW_PIN: extracted source; REVIEW_PACKAGE: extracted round-11 package.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

SOURCE = Path(os.environ['REVIEW_PIN'])
PACKAGE = Path(os.environ['REVIEW_PACKAGE'])
PIN = 'ab52a014dba842893f9645b0a9969458cc060954'


@pytest.mark.parametrize('damage', [
    'control', 'missing_case', 'duplicate_case', 'wrong_sizes', 'negative_wall',
    'exit_false', 'exit_float', 'failed_case', 'failed_then_passed', 'passed_then_failed',
])
def test_i9_lane_refuses_invalid_evidence(tmp_path, damage):
    original = PACKAGE / 'build/i9-named-runner/floor-2'
    root = ET.parse(original / 'junit.xml')
    prop = next(p for p in root.iter('property') if p.get('name') == 'veracium_0055_i9')
    record = json.loads(prop.get('value'))
    if damage == 'missing_case':
        record['cases'].pop()
    if damage == 'duplicate_case':
        record['cases'].append(copy.deepcopy(record['cases'][0]))
    if damage == 'wrong_sizes':
        record['cases'][0]['sizes_bytes'] = [1, 2, 3]
    if damage == 'negative_wall':
        record['cases'][0]['median_s'] = [-1, -1, -1]
    prop.set('value', json.dumps(record))
    tc = next(t for t in root.iter('testcase') if t.get('classname') == 'tests.test_0055_recogniser'
              and t.get('name', '').startswith('test_i9_'))
    suite = next(s for s in root.iter('testsuite') if tc in list(s))
    if damage in ('failed_case', 'failed_then_passed', 'passed_then_failed'):
        clean = copy.deepcopy(tc)
        ET.SubElement(tc, 'failure', message='independent planted I9 failure').text = 'assert False'
        if damage == 'failed_then_passed':
            suite.append(clean)
        elif damage == 'passed_then_failed':
            suite.insert(0, clean)
    # Keep the suite's summary consistent with its testcase records.
    for s in root.iter('testsuite'):
        children = list(s.iter('testcase'))
        s.set('tests', str(len(children)))
        for attribute, tag in [('failures', 'failure'), ('errors', 'error'), ('skipped', 'skipped')]:
            s.set(attribute, str(sum(t.find(tag) is not None for t in children)))
    root.write(tmp_path / 'junit.xml', encoding='utf-8', xml_declaration=True)
    manifest = json.loads((original / 'manifest.json').read_text())
    manifest['files']['junit.xml'] = hashlib.sha256((tmp_path / 'junit.xml').read_bytes()).hexdigest()
    if damage == 'exit_false':
        manifest['exit'] = False
    if damage == 'exit_float':
        manifest['exit'] = 0.0
    (tmp_path / 'manifest.json').write_text(json.dumps(manifest))
    run = subprocess.run([sys.executable, '-I', '-B',
        str(SOURCE / 'specs/evidence/0055/i9_from_ci.py'), PIN,
        str(SOURCE / 'tests/test_0055_recogniser.py'), str(tmp_path)], capture_output=True, text=True)
    if damage == 'control':
        assert run.returncode == 0, run.stdout + run.stderr
    else:
        assert run.returncode != 0, f'{damage} was accepted:\n{run.stdout}{run.stderr}'
        reasons = {'missing_case': ('case-missing:',), 'duplicate_case': ('case-duplicate:',),
            'wrong_sizes': ('sizes:',), 'negative_wall': ('median:',),
            'exit_false': ('job-exit:',), 'exit_float': ('job-exit:',),
            'failed_case': ('test-not-passed:',),
            'failed_then_passed': ('test-not-passed:', 'test-duplicate:'),
            'passed_then_failed': ('test-not-passed:', 'test-duplicate:')}
        assert any(reason in run.stdout for reason in reasons[damage]), run.stdout + run.stderr
