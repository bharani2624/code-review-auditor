import threading

import pytest

from auditor.context import (
    clear_context,
    get_repo_path,
    get_tool_timeout,
    set_repo_path,
    set_tool_timeout,
)


@pytest.fixture(autouse=True)
def _reset_context():
    # ContextVar state persists for the lifetime of the thread that set it -
    # without this, whichever test runs first to call set_repo_path() would
    # leak its value into every later test in this process/thread, silently
    # making the "raises when unset" tests order-dependent instead of correct.
    clear_context()
    yield
    clear_context()


def test_get_repo_path_raises_when_unset():
    with pytest.raises(RuntimeError, match="repo_path not set"):
        get_repo_path()


def test_get_tool_timeout_raises_when_unset():
    with pytest.raises(RuntimeError, match="tool_timeout not set"):
        get_tool_timeout()


def test_set_then_get_round_trips_in_same_thread():
    set_repo_path("/tmp/fake_repo")
    set_tool_timeout(42)
    assert get_repo_path() == "/tmp/fake_repo"
    assert get_tool_timeout() == 42


def test_contextvar_set_in_main_thread_is_invisible_to_a_new_thread():
    # This is the exact gotcha run_batch_node.py's comment documents: a plain
    # ContextVar set here (main test thread) must NOT leak into a separate OS
    # thread - proving why set_repo_path() has to be called from inside the
    # code that actually runs on the worker thread, not once upfront.
    set_repo_path("/tmp/main-thread-repo")

    seen_error = {}

    def _in_new_thread():
        try:
            get_repo_path()
        except RuntimeError as e:
            seen_error["raised"] = str(e)

    thread = threading.Thread(target=_in_new_thread)
    thread.start()
    thread.join()

    assert "raised" in seen_error
    assert "repo_path not set" in seen_error["raised"]
