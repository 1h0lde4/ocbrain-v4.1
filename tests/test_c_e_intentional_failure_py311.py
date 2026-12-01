"""TEMPORARY C-e E5 hosted-evidence file. Fails ONLY on Python 3.11, is not in the known-failure
allowlist, and is removed by a revert commit. It must never be merged."""
import sys


def test_c_e_intentional_failure_python_311_only() -> None:
    assert sys.version_info[:2] != (3, 11), "C-e E5: intentional Python 3.11-only failure (temporary evidence commit)"
