import subprocess

import pytest


@pytest.fixture
def tmp_git_repo(tmp_path):
    repo_path = tmp_path / "repo"
    repo_path.mkdir()

    def run(*args):
        subprocess.run(["git", *args], cwd=repo_path, check=True, capture_output=True)

    run("init", "-q")
    run("config", "user.email", "test@example.com")
    run("config", "user.name", "Test")

    (repo_path / "app.py").write_text("def add(a, b):\n    return a + b\n")
    run("add", "app.py")
    run("commit", "-q", "-m", "base")
    run("branch", "-q", "-m", "main")
    run("checkout", "-q", "-b", "feature")

    (repo_path / "app.py").write_text("import os\n\n\ndef add(a, b):\n    return a + b\n")
    run("add", "app.py")
    run("commit", "-q", "-m", "feature")

    return str(repo_path)
