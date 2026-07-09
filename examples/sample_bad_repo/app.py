import os
import subprocess


def add(a, b):
    return a + b


def run_command(cmd):
    subprocess.run(cmd, shell=True)
