import os
import subprocess


def add(a, b):
    return a + b


def run_command(cmd):
    # NOTE: shell=True is intentionally left in place for this demo fixture -
    # it's the finding semgrep is supposed to catch.
    subprocess.run(cmd, shell=True)
