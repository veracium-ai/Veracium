"""Controller-side pytest report journal, used only for review-run observability."""
import json
import os
from pathlib import Path


def pytest_collection_finish(session):
    path = os.environ.get('REVIEW_COLLECTION_FILE')
    if path and not os.environ.get('PYTEST_XDIST_WORKER'):
        Path(path).write_text(json.dumps([item.nodeid for item in session.items], indent=2)+'\n')


def pytest_runtest_logreport(report):
    if os.environ.get('PYTEST_XDIST_WORKER'):
        return
    path = os.environ.get('REVIEW_TEST_JOURNAL')
    if not path:
        return
    item = {'nodeid': report.nodeid, 'when': report.when, 'outcome': report.outcome,
            'duration': report.duration}
    if report.failed or report.skipped:
        item['longrepr'] = str(report.longrepr)
    with Path(path).open('a') as f:
        f.write(json.dumps(item)+'\n')
