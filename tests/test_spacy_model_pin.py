"""Regression checks for the pinned optional spaCy model artifact."""

from __future__ import annotations

import tomllib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_setup_uses_the_manifest_pinned_spacy_wheel_and_digest():
    manifest = tomllib.loads(
        (ROOT / "config" / "models_manifest.toml").read_text(encoding="utf-8")
    )
    model = manifest["spacy"]["en_core_web_sm"]
    setup = (ROOT / "setup.sh").read_text(encoding="utf-8")
    step = setup.split("step_spacy_model() {", 1)[1].split("\n}", 1)[0]

    assert model["version"] == "3.7.1"
    assert len(model["sha256"]) == 64
    assert all(character in "0123456789abcdef" for character in model["sha256"])
    pinned_url = f'{model["wheel_url"]}#sha256={model["sha256"]}'
    assert f'SPACY_WHL="{pinned_url}"' in step
    assert "pip_install " in step
    assert "python -m spacy download en_core_web_sm" not in step
    assert '__version__ == "3.7.1"' not in step  # the installer validates installed distribution metadata instead
    assert 'read_text("direct_url.json")' in step
    assert 'archive_info = direct_url.get("archive_info", {})' in step
    assert 'hashes.get("sha256")' in step
    assert model["sha256"] in step

    # The wheel's metadata requires spaCy >=3.7.2,<3.8.0; every project
    # installation declaration must preserve that compatibility range.
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert '"spacy>=3.7.2,<3.8.0"' in pyproject
    assert "spacy>=3.7.2,<3.8.0" in requirements
    assert '"spacy>=3.7.2,<3.8.0"' in step or '"spacy>=3.7.2,<3.8.0"' in (
        ROOT / "setup.sh"
    ).read_text(encoding="utf-8")
