import shutil
import threading
import time
from pathlib import Path

import pytest

from design_companion import runner as r

pytestmark = pytest.mark.real_claude
SAMPLE = Path(__file__).parents[1] / "sample_project"


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    p = tmp_path_factory.mktemp("real") / "sample_project"
    shutil.copytree(SAMPLE, p, ignore=shutil.ignore_patterns("__pycache__"))
    (p / r.DESIGN_DIR).mkdir()
    return p


def test_start_continue_write(project):
    a = r.start(project, "Remember the word PINEAPPLE-7. Answer with just OK.", model=r.OPUS)
    assert a.session_id and not a.is_error and a.models_used == [r.OPUS]
    b = r.continue_session(project, a.session_id, "Which word? Answer with just the word. Also create the "
                           f"file {r.DESIGN_DIR}/inside.txt containing hi.", model=r.OPUS)
    assert b.session_id == a.session_id and not b.is_error
    assert "PINEAPPLE-7" in b.result
    assert (project / r.DESIGN_DIR / "inside.txt").exists()
    assert isinstance(b.permission_denials, list)


def test_stop_live_line_fallback(project):
    lines, pids = [], []
    a = r.start(project, "Remember the word KIWI-3. Answer with just OK.", model=r.OPUS)

    def stopper():  # stop at the first live line
        while not lines:
            time.sleep(0.2)
        r.stop(pids[0])

    threading.Thread(target=stopper, daemon=True).start()
    b = r.continue_session(project, a.session_id, "Read every file in this project one by one, then write "
                           "a long review of each.", model=r.OPUS, on_line=lines.append, on_start=pids.append)
    assert lines and b.stopped and not r.is_alive(pids[0])
    c = r.continue_session(project, a.session_id, "Which word did I ask you to remember? Just the word.",
                           model=r.OPUS)
    assert not c.is_error and "KIWI-3" in c.result
    # an unavailable model falls back to Opus 5.5
    d = r.start(project, "Answer with just OK.", model="claude-not-a-model-9")
    assert not d.is_error and r.OPUS in d.models_used
