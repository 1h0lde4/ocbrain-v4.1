from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import complete_license_inventory as inventory


def _write_report(tmp_path: Path, record: dict) -> Path:
    report = tmp_path / "licenses.json"
    report.write_text(json.dumps([record]), encoding="utf-8")
    return report


def _record(version: str = "0.7.6", license_value: str = "UNKNOWN", name: str = "chroma-hnswlib") -> dict:
    return {
        "Name": name,
        "Version": version,
        "License": license_value,
        "LicenseTexts": [],
    }


def test_cuda_toolkit_1322_metadata_only_package_is_not_misclassified_as_software(tmp_path, monkeypatch):
    class FakeDistribution:
        version = "13.2.2"
        metadata = {"Name": "cuda-toolkit"}
        files = [
            "cuda_toolkit-13.2.2.dist-info/METADATA",
            "cuda_toolkit-13.2.2.dist-info/RECORD",
            "cuda_toolkit-13.2.2.dist-info/WHEEL",
        ]

    monkeypatch.setattr(inventory, "_find_distribution", lambda *args, **kwargs: FakeDistribution())
    report = _write_report(tmp_path, _record("13.2.2", name="cuda-toolkit"))

    completed, exclusions, changed = inventory.complete_report(report)

    assert completed == []
    assert len(exclusions) == 1
    assert exclusions[0].startswith("metadata-only package excluded from software license-text inventory: cuda-toolkit 13.2.2")
    assert changed is True
    assert json.loads(report.read_text(encoding="utf-8")) == []


def test_cuda_toolkit_metadata_only_exception_rejects_software_files(tmp_path, monkeypatch):
    class FakeDistribution:
        version = "13.2.2"
        metadata = {"Name": "cuda-toolkit"}
        files = [
            "cuda_toolkit-13.2.2.dist-info/METADATA",
            "cuda_toolkit-13.2.2.dist-info/RECORD",
            "cuda_toolkit/__init__.py",
        ]

    monkeypatch.setattr(inventory, "_find_distribution", lambda *args, **kwargs: FakeDistribution())
    report = _write_report(tmp_path, _record("13.2.2", name="cuda-toolkit"))

    with pytest.raises(ValueError, match="metadata-only declaration"):
        inventory.complete_report(report)

def test_exact_chroma_hnswlib_release_uses_pinned_upstream_license(tmp_path):
    report = _write_report(tmp_path, _record())

    completed, fallbacks, changed = inventory.complete_report(report, search_paths=[])

    result = json.loads(report.read_text(encoding="utf-8"))[0]
    source = result["LicenseTextSources"][0]
    assert completed == ["chroma-hnswlib 0.7.6"]
    assert fallbacks == []
    assert changed is True
    assert result["License"] == "Apache-2.0"
    assert len(result["LicenseTexts"]) == 1
    assert result["LicenseTexts"][0].startswith("                                 Apache License")
    assert source["path"] == "licenses/third-party/chroma-hnswlib-0.7.6-LICENSE"
    assert source["gitBlobSha1"] == "8dada3edaf50dbc082c9a125058f25def75e625a"
    assert source["bytes"] == 11357
    assert source["source"] == "https://github.com/chroma-core/hnswlib/blob/0.7.6/LICENSE"
    assert source["sourceCommit"] == "1aaa5e12320d0bf39844d4fb4fd9504c272c44e2"
    assert len(source["sha256"]) == 64


def test_chroma_hnswlib_073_uses_its_exact_pinned_upstream_license(tmp_path):
    report = _write_report(tmp_path, _record("0.7.3"))

    completed, fallbacks, changed = inventory.complete_report(report, search_paths=[])

    result = json.loads(report.read_text(encoding="utf-8"))[0]
    source = result["LicenseTextSources"][0]
    assert completed == ["chroma-hnswlib 0.7.3"]
    assert fallbacks == []
    assert changed is True
    assert result["License"] == "Apache-2.0"
    assert len(result["LicenseTexts"]) == 1
    assert source["path"] == "licenses/third-party/chroma-hnswlib-0.7.3-LICENSE"
    assert source["gitBlobSha1"] == "8dada3edaf50dbc082c9a125058f25def75e625a"
    assert source["source"] == "https://github.com/chroma-core/hnswlib/blob/0.7.3/LICENSE"
    assert source["sourceCommit"] == "d52dd85106c5a1955a7dbd745a76ba2a8259451a"

def test_tokenizers_0222_uses_its_exact_pinned_upstream_license(tmp_path):
    report = _write_report(tmp_path, _record("0.22.2", "Apache Software License", "tokenizers"))

    completed, fallbacks, changed = inventory.complete_report(report, search_paths=[])

    result = json.loads(report.read_text(encoding="utf-8"))[0]
    source = result["LicenseTextSources"][0]
    assert completed == ["tokenizers 0.22.2"]
    assert fallbacks == []
    assert changed is True
    assert result["License"] == "Apache Software License"
    assert result["LicenseTexts"][0].startswith("                                 Apache License")
    assert source["path"] == "licenses/third-party/tokenizers-0.22.2-LICENSE"
    assert source["gitBlobSha1"] == "261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64"
    assert source["source"] == "https://github.com/huggingface/tokenizers/blob/v0.22.2/LICENSE"
    assert source["sourceCommit"] == "f383101a26663708484cac0727792aad74f78234"


def test_pyobjc_core_131_uses_pinned_upstream_license_text(tmp_path):
    report = _write_report(tmp_path, _record("13.1", "MIT", "pyobjc-core"))

    completed, fallbacks, changed = inventory.complete_report(report, search_paths=[])

    result = json.loads(report.read_text(encoding="utf-8"))[0]
    source = result["LicenseTextSources"][0]
    assert completed == ["pyobjc-core 13.1"]
    assert fallbacks == []
    assert changed is True
    assert result["License"] == "MIT"
    assert result["LicenseTexts"][0].startswith("(This is the MIT license")
    assert source["path"] == "licenses/third-party/pyobjc-core-13.1-LICENSE"
    assert source["gitBlobSha1"] == "bc7b17ba4d0a4a8fd5afac8a6c11a2342c57c392"
    assert source["source"] == "https://github.com/ronaldoussoren/pyobjc/blob/902694ce2c3409f166a8377b024fd9c1947097f0/pyobjc-core/License.txt"
    assert source["sourceCommit"] == "902694ce2c3409f166a8377b024fd9c1947097f0"


def test_distribution_version_comparison_uses_pep440_normalization(monkeypatch):
    class FakeDistribution:
        version = "0.8.1.post1"
        metadata = {"Name": "example-distribution"}
    import importlib.metadata
    monkeypatch.setattr(importlib.metadata, 'distributions', lambda **kwargs: [FakeDistribution()])
    assert inventory._find_distribution("example-distribution", "0.8.1post1", None).version == "0.8.1.post1"


def test_exact_version_override_updates_unknown_license_even_if_text_already_exists(tmp_path):
    record = _record()
    record["LicenseTexts"] = ["Existing verified text"]
    report = _write_report(tmp_path, record)

    completed, _, changed = inventory.complete_report(report, search_paths=[])

    result = json.loads(report.read_text(encoding="utf-8"))[0]
    assert completed == ["chroma-hnswlib 0.7.6"]
    assert changed is True
    assert result["License"] == "Apache-2.0"
    assert result["LicenseTexts"] == ["Existing verified text"]


def test_license_override_is_not_applied_to_a_different_version(tmp_path):
    report = _write_report(tmp_path, _record("0.7.7"))
    original = report.read_text(encoding="utf-8")

    with pytest.raises(ValueError, match="has no identified license"):
        inventory.complete_report(report, search_paths=[])

    assert report.read_text(encoding="utf-8") == original


def test_license_override_rejects_conflicting_installed_metadata(tmp_path):
    report = _write_report(tmp_path, _record(license_value="MIT"))

    with pytest.raises(ValueError, match="pinned upstream source identifies"):
        inventory.complete_report(report, search_paths=[])


def test_license_override_verifies_windows_crlf_checkout_against_git_blob(tmp_path, monkeypatch):
    scripts_dir = tmp_path / 'scripts'
    license_dir = tmp_path / 'licenses' / 'third-party'
    scripts_dir.mkdir(parents=True)
    license_dir.mkdir(parents=True)
    fake_script = scripts_dir / 'complete_license_inventory.py'
    fake_script.write_text('# test path root', encoding='utf-8')
    repository_root = Path(inventory.__file__).resolve().parents[1]
    upstream = (repository_root / 'licenses' / 'third-party' / 'tokenizers-0.22.2-LICENSE').read_bytes()
    crlf_checkout = upstream.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
    (license_dir / 'tokenizers-0.22.2-LICENSE').write_bytes(crlf_checkout)
    monkeypatch.setattr(inventory, '__file__', str(fake_script))
    report = _write_report(tmp_path, _record('0.22.2', 'Apache Software License', 'tokenizers'))

    completed, fallbacks, changed = inventory.complete_report(report, search_paths=[])

    result = json.loads(report.read_text(encoding='utf-8'))[0]
    source = result['LicenseTextSources'][0]
    assert completed == ['tokenizers 0.22.2']
    assert fallbacks == []
    assert changed is True
    assert source['gitBlobSha1'] == '261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64'
    assert source['bytes'] == len(upstream)
    assert source['sha256'] == inventory.hashlib.sha256(upstream).hexdigest()
    assert result['LicenseTexts'][0] == upstream.decode('utf-8')


def test_license_override_rejects_modified_vendored_license(tmp_path, monkeypatch):
    scripts_dir = tmp_path / "scripts"
    license_dir = tmp_path / "licenses" / "third-party"
    scripts_dir.mkdir(parents=True)
    license_dir.mkdir(parents=True)
    fake_script = scripts_dir / "complete_license_inventory.py"
    fake_script.write_text("# test path root", encoding="utf-8")
    (license_dir / "chroma-hnswlib-0.7.6-LICENSE").write_text(
        "not the upstream license", encoding="utf-8"
    )
    monkeypatch.setattr(inventory, "__file__", str(fake_script))
    report = _write_report(tmp_path, _record())

    with pytest.raises(ValueError, match="Git blob check failed"):
        inventory.complete_report(report, search_paths=[])

