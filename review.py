"""Entry point for running from a cloned repo without installing the package,
e.g. `python review.py --head feature`. If installed (`pip install -e .`),
prefer the `code-review-auditor` console command instead - see README.md.
"""

from auditor.cli import app

if __name__ == "__main__":
    app()
