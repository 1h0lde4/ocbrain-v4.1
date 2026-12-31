"""Tests for the release packaging helper scripts and builder internals."""

import base64
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pathlib import Path as _Path

BUILDER_PATH = _Path(__file__).resolve().parents[1] / "install" / "build.py"
SPEC = importlib.util.spec_from_file_location("ocbrain_release_builder", BUILDER_PATH)
assert SPEC is not None and SPEC.loader is not None
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)

SCRIPTS_DIR = _Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import complete_license_inventory as cli  # noqa: E402
import verify_release_assets as vra  # noqa: E402


# ---------------------------------------------------------------------------
# complete_license_inventory.py
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "value,expected",
    [
        (None, True),
        ("", True),
        ("  ", True),
        ("UNKNOWN", True),
        ("NOASSERTION", True),
        ("unknown", True),
        (["UNKNOWN"], True),
        (["NOASSERTION", "  "], True),
        (["MIT license text"], False),
        (["MIT text", "Apache text"], False),
    ],
)
def test_license_texts_are_missing(value, expected):
    assert cli.license_texts_are_missing({"LicenseTexts": value}, "record") is expected


def test_license_texts_are_missing_mixed_placeholder_and_text_raises():
    record = {"LicenseTexts": ["UNKNOWN", "MIT license text"]}
    with pytest.raises(ValueError, match="mixes placeholder and text entries"):
        cli.license_texts_are_missing(record, "record")


def test_license_texts_are_missing_non_string_entry_raises():
    record = {"LicenseTexts": ["MIT text", 123]}
    with pytest.raises(ValueError, match="contains a non-string entry"):
        cli.license_texts_are_missing(record, "record")


def test_license_texts_are_missing_not_string_or_list_raises():
    record = {"LicenseTexts": 42}
    with pytest.raises(ValueError, match="is not a string or list"):
        cli.license_texts_are_missing(record, "record")


@pytest.mark.parametrize(
    "license_value,expected",
    [
        ("Apache-2.0", True),
        ("Apache-2.0; MIT", False),
        ("MIT", False),
        ("", False),
        ("UNKNOWN", False),
    ],
)
def test_allowed_common_license_fallback(license_value, expected):
    assert cli._allowed_common_license_fallback(license_value) is expected


@pytest.mark.parametrize(
    "name,expected",
    [
        ("My-Package", "my-package"),
        ("my_package", "my-package"),
        ("My.Package", "my-package"),
        ("already-normalized", "already-normalized"),
    ],
)
def test_normalize_name(name, expected):
    assert cli.normalize_name(name) == expected


def test_complete_report_completes_missing_texts(monkeypatch, tmp_path):
    report = tmp_path / "third-party-licenses.json"
    report.write_text(
        json.dumps(
            [
                {
                    "Name": "mdurl",
                    "Version": "0.1.2",
                    "License": "MIT",
                    "LicenseTexts": "UNKNOWN",
                }
            ]
        ),
        encoding="utf-8",
    )

    fake_texts = ["MIT License\n"]
    fake_sources = [{"path": "LICENSE", "sha256": "abc", "recordHash": "sha256=abc", "bytes": 13}]

    def fake_find(name, version, search_paths=None):
        class FakeDist:
            pass

        FakeDist.version = version
        return FakeDist()

    monkeypatch.setattr(cli, "_find_distribution", fake_find)
    monkeypatch.setattr(
        cli,
        "_collect_verified_license_texts",
        lambda dist, name, version: (fake_texts, fake_sources),
    )

    completed, fallbacks, changed = cli.complete_report(report)
    assert changed is True
    assert completed == ["mdurl 0.1.2"]
    assert fallbacks == []

    updated = json.loads(report.read_text(encoding="utf-8"))
    assert updated[0]["LicenseTexts"] == fake_texts
    assert updated[0]["LicenseTextSources"] == fake_sources


def test_complete_report_apache_fallback(monkeypatch, tmp_path):
    report = tmp_path / "third-party-licenses.json"
    report.write_text(
        json.dumps(
            [
                {
                    "Name": "some-pkg",
                    "Version": "1.0",
                    "License": "Apache-2.0",
                    "LicenseTexts": "UNKNOWN",
                }
            ]
        ),
        encoding="utf-8",
    )

    def fake_find(name, version, search_paths=None):
        raise LookupError("not installed")

    monkeypatch.setattr(cli, "_find_distribution", fake_find)

    completed, fallbacks, changed = cli.complete_report(report)
    assert changed is True
    assert completed == []
    assert fallbacks == ["some-pkg 1.0 (not installed)"]

    # License text uses the allowed Apache fallback; the report still records
    # that the installed distribution could not be resolved for NOTICE scanning.
    result = json.loads(report.read_text(encoding="utf-8"))[0]
    assert result["LicenseTexts"] == "UNKNOWN"
    assert result["NoticeFileScan"]["status"] == "distribution-unavailable"


def test_complete_report_unresolved_raises(monkeypatch, tmp_path):
    report = tmp_path / "third-party-licenses.json"
    report.write_text(
        json.dumps(
            [
                {
                    "Name": "some-pkg",
                    "Version": "1.0",
                    "License": "MIT",
                    "LicenseTexts": "UNKNOWN",
                }
            ]
        ),
        encoding="utf-8",
    )

    def fake_find(name, version, search_paths=None):
        raise LookupError("not installed")

    monkeypatch.setattr(cli, "_find_distribution", fake_find)

    with pytest.raises(ValueError, match="could not be completed"):
        cli.complete_report(report)


def test_complete_report_malformed_json_raises(tmp_path):
    report = tmp_path / "bad.json"
    report.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError, match="cannot read a valid third-party license inventory"):
        cli.complete_report(report)


def test_complete_report_empty_list_raises(tmp_path):
    report = tmp_path / "empty.json"
    report.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="empty or malformed"):
        cli.complete_report(report)


def test_complete_report_collects_record_verified_notice_files(tmp_path, monkeypatch):
    root = tmp_path / "site-packages"
    root.mkdir()
    notice_a = b"Third-party notice A.\n"
    notice_b = b"Third-party notice B.\n"
    files = {}

    class FakeHash:
        mode = "sha256"

        def __init__(self, value):
            self.value = value

    class FakeEntry:
        def __init__(self, relative, data):
            self.relative = relative
            self.data = data
            digest = hashlib.sha256(data).digest()
            self.hash = FakeHash(base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii"))
            self.size = len(data)

        def __str__(self):
            return self.relative

        def locate(self):
            return root / self.relative

    for relative, data in (
        ("notice_pkg-1.0.dist-info/NOTICE.txt", notice_a),
        ("notice_pkg-1.0.dist-info/THIRD-PARTY-NOTICES.md", notice_b),
        ("notice_pkg-1.0.dist-info/licenses/LICENSE", b"not a NOTICE file"),
        ("notice_pkg-1.0.dist-info/METADATA", b"metadata"),
    ):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        files[relative] = FakeEntry(relative, data)

    class FakeDistribution:
        version = "1.0"
        metadata = {"Name": "notice-pkg"}

        @staticmethod
        def locate_file(path):
            return root / path

    FakeDistribution.files = list(files.values())
    monkeypatch.setattr(cli, "_find_distribution", lambda *args, **kwargs: FakeDistribution())
    report = tmp_path / "third-party-licenses.json"
    original = {
        "Name": "notice-pkg",
        "Version": "1.0",
        "License": "MIT",
        "LicenseTexts": ["MIT license text"],
        "NoticeText": ["UNKNOWN"],
    }
    report.write_text(json.dumps([original]), encoding="utf-8")

    completed, fallbacks, changed = cli.complete_report(report)
    result = json.loads(report.read_text(encoding="utf-8"))[0]

    assert completed == []
    assert fallbacks == []
    assert changed is True
    assert result["NoticeText"] == [notice_a.decode(), notice_b.decode()]
    assert [item["path"] for item in result["NoticeTextSources"]] == [
        "notice_pkg-1.0.dist-info/NOTICE.txt",
        "notice_pkg-1.0.dist-info/THIRD-PARTY-NOTICES.md",
    ]
    assert all(len(item["sha256"]) == 64 for item in result["NoticeTextSources"])
    assert result["NoticeFileScan"] == {
        "status": "verified-record-listed-notice-files",
        "recordEntries": 4,
        "matchedFiles": 2,
    }


def test_complete_report_records_no_notice_file_as_bounded_negative_evidence(tmp_path, monkeypatch):
    root = tmp_path / "site-packages"
    root.mkdir()

    class FakeEntry:
        def __init__(self, relative):
            self.relative = relative

        def __str__(self):
            return self.relative

    class FakeDistribution:
        version = "1.0"
        metadata = {"Name": "notice-pkg"}
        files = [FakeEntry("notice_pkg-1.0.dist-info/METADATA")]

    monkeypatch.setattr(cli, "_find_distribution", lambda *args, **kwargs: FakeDistribution())
    report = tmp_path / "third-party-licenses.json"
    report.write_text(json.dumps([{
        "Name": "notice-pkg",
        "Version": "1.0",
        "License": "MIT",
        "LicenseTexts": ["MIT license text"],
        "NoticeText": ["UNKNOWN"],
    }]), encoding="utf-8")

    _, _, changed = cli.complete_report(report)
    result = json.loads(report.read_text(encoding="utf-8"))[0]
    assert changed is True
    assert result["NoticeText"] == ["UNKNOWN"]
    assert result["NoticeTextSources"] == []
    assert result["NoticeFileScan"] == {
        "status": "no-record-listed-notice-files",
        "recordEntries": 1,
        "matchedFiles": 0,
    }


def test_complete_report_rejects_modified_notice_file_record_hash(tmp_path, monkeypatch):
    root = tmp_path / "site-packages"
    root.mkdir()
    relative = "notice_pkg-1.0.dist-info/NOTICE"
    notice = root / relative
    notice.parent.mkdir(parents=True)
    notice.write_text("modified notice text", encoding="utf-8")

    class FakeHash:
        mode = "sha256"
        value = "not-the-record-hash"

    class FakeEntry:
        hash = FakeHash()
        size = notice.stat().st_size

        def __str__(self):
            return relative

        def locate(self):
            return notice

    class FakeDistribution:
        version = "1.0"
        metadata = {"Name": "notice-pkg"}
        files = [FakeEntry()]

        @staticmethod
        def locate_file(path):
            return root / path

    monkeypatch.setattr(cli, "_find_distribution", lambda *args, **kwargs: FakeDistribution())
    report = tmp_path / "third-party-licenses.json"
    original = [{
        "Name": "notice-pkg",
        "Version": "1.0",
        "License": "MIT",
        "LicenseTexts": ["MIT license text"],
        "NoticeText": ["UNKNOWN"],
    }]
    report.write_text(json.dumps(original), encoding="utf-8")

    with pytest.raises(ValueError, match="RECORD sha256 verification failed for NOTICE file"):
        cli.complete_report(report)
    assert json.loads(report.read_text(encoding="utf-8")) == original


def test_complete_report_rejects_notice_record_path_traversal(tmp_path, monkeypatch):
    root = tmp_path / "site-packages"
    root.mkdir()
    outside = tmp_path / "NOTICE"
    outside.write_text("outside notice", encoding="utf-8")

    class FakeHash:
        mode = "sha256"
        value = "unused"

    class FakeEntry:
        hash = FakeHash()
        size = outside.stat().st_size

        def __str__(self):
            return "../NOTICE"

        def locate(self):
            return outside

    class FakeDistribution:
        version = "1.0"
        metadata = {"Name": "notice-pkg"}
        files = [FakeEntry()]

        @staticmethod
        def locate_file(path):
            return root / path

    monkeypatch.setattr(cli, "_find_distribution", lambda *args, **kwargs: FakeDistribution())
    report = tmp_path / "third-party-licenses.json"
    report.write_text(json.dumps([{
        "Name": "notice-pkg",
        "Version": "1.0",
        "License": "MIT",
        "LicenseTexts": ["MIT license text"],
        "NoticeText": ["UNKNOWN"],
    }]), encoding="utf-8")

    with pytest.raises(ValueError, match="unsafe NOTICE file path in RECORD"):
        cli.complete_report(report)


def test_complete_report_rejects_notice_symlink_outside_distribution_root(tmp_path, monkeypatch):
    root = tmp_path / "site-packages"
    package_root = root / "notice_pkg-1.0.dist-info"
    package_root.mkdir(parents=True)
    outside = tmp_path / "external-NOTICE"
    outside.write_text("external notice", encoding="utf-8")
    relative = "notice_pkg-1.0.dist-info/NOTICE"
    link = root / relative
    link.symlink_to(outside)
    data = outside.read_bytes()

    class FakeHash:
        mode = "sha256"
        value = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")

    class FakeEntry:
        hash = FakeHash()
        size = len(data)

        def __str__(self):
            return relative

        def locate(self):
            return link

    class FakeDistribution:
        version = "1.0"
        metadata = {"Name": "notice-pkg"}
        files = [FakeEntry()]

        @staticmethod
        def locate_file(path):
            return root / path

    monkeypatch.setattr(cli, "_find_distribution", lambda *args, **kwargs: FakeDistribution())
    report = tmp_path / "third-party-licenses.json"
    report.write_text(json.dumps([{
        "Name": "notice-pkg",
        "Version": "1.0",
        "License": "MIT",
        "LicenseTexts": ["MIT license text"],
        "NoticeText": ["UNKNOWN"],
    }]), encoding="utf-8")

    with pytest.raises(ValueError, match="NOTICE file escapes the distribution root"):
        cli.complete_report(report)


def test_complete_report_no_missing_license_texts_still_scans_notice_record(tmp_path, monkeypatch):
    report = tmp_path / "third-party-licenses.json"
    report.write_text(
        json.dumps(
            [
                {
                    "Name": "some-pkg",
                    "Version": "1.0",
                    "License": "MIT",
                    "LicenseTexts": ["MIT License\n"],
                }
            ]
        ),
        encoding="utf-8",
    )
    found = []

    class FakeDistribution:
        files = None

    def fake_find(name, version, search_paths=None):
        found.append((name, version))
        return FakeDistribution()

    monkeypatch.setattr(cli, "_find_distribution", fake_find)

    completed, fallbacks, changed = cli.complete_report(report)
    assert changed is True
    assert completed == []
    assert fallbacks == []
    assert found == [("some-pkg", "1.0")]
    record = json.loads(report.read_text(encoding="utf-8"))[0]
    assert record["NoticeFileScan"]["status"] == "record-unavailable"


def test_main_exits_zero_when_completed(tmp_path, monkeypatch, capsys):
    report = tmp_path / "third-party-licenses.json"
    report.write_text(
        json.dumps(
            [
                {
                    "Name": "some-pkg",
                    "Version": "1.0",
                    "License": "MIT",
                    "LicenseTexts": "UNKNOWN",
                }
            ]
        ),
        encoding="utf-8",
    )

    fake_texts = ["MIT License\n"]
    fake_sources = [{"path": "LICENSE", "sha256": "abc", "recordHash": "sha256=abc", "bytes": 13}]
    monkeypatch.setattr(cli, "_find_distribution", lambda name, version, search_paths=None: object())
    monkeypatch.setattr(
        cli,
        "_collect_verified_license_texts",
        lambda dist, name, version: (fake_texts, fake_sources),
    )

    assert cli.main(["--report", str(report)]) == 0
    captured = capsys.readouterr()
    assert "Completed LicenseTexts" in captured.out


def test_main_exits_one_on_failure(tmp_path, monkeypatch, capsys):
    report = tmp_path / "third-party-licenses.json"
    report.write_text("not json", encoding="utf-8")
    assert cli.main(["--report", str(report)]) == 1
    captured = capsys.readouterr()
    assert "ERROR:" in captured.err


# ---------------------------------------------------------------------------
# verify_release_assets.py
# ---------------------------------------------------------------------------

VALID_SBOM = {
    "bomFormat": "CycloneDX",
    "specVersion": "1.6",
    "components": [{"name": "pkg-a", "version": "1.0"}, {"name": "pkg-b", "version": "2.0"}],
}

VALID_LICENSE_RECORD = {
    "Name": "pkg-a",
    "Version": "1.0",
    "License": "MIT",
    "LicenseTexts": ["MIT License text\n"],
    "NoticeText": ["UNKNOWN"],
    "NoticeTextSources": [],
    "NoticeFileScan": {
        "status": "no-record-listed-notice-files",
        "recordEntries": 4,
        "matchedFiles": 0,
    },
}

VALID_FREEZE = "pkg-a==1.0\npkg-b==2.0\n"


def _write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def test_validate_sbom_valid(tmp_path):
    path = tmp_path / "sbom.cdx.json"
    _write_json(path, VALID_SBOM)
    vra.validate_sbom(path)  # should not raise


def test_validate_sbom_not_object(tmp_path):
    path = tmp_path / "sbom.cdx.json"
    _write_json(path, [1, 2, 3])
    with pytest.raises(ValueError, match="not a JSON object"):
        vra.validate_sbom(path)


def test_validate_sbom_wrong_bomformat(tmp_path):
    path = tmp_path / "sbom.cdx.json"
    _write_json(path, {"bomFormat": "Other", "components": []})
    with pytest.raises(ValueError, match="not a CycloneDX document"):
        vra.validate_sbom(path)


def test_validate_sbom_no_components(tmp_path):
    path = tmp_path / "sbom.cdx.json"
    _write_json(path, {"bomFormat": "CycloneDX"})
    with pytest.raises(ValueError, match="no component inventory"):
        vra.validate_sbom(path)


def test_validate_sbom_component_missing_name(tmp_path):
    path = tmp_path / "sbom.cdx.json"
    _write_json(
        path,
        {"bomFormat": "CycloneDX", "components": [{"version": "1.0"}]},
    )
    with pytest.raises(ValueError, match="malformed"):
        vra.validate_sbom(path)


def test_validate_license_report_valid(tmp_path):
    path = tmp_path / "third-party-licenses-linux.json"
    _write_json(path, [VALID_LICENSE_RECORD])
    vra.validate_license_report(path)  # should not raise


def test_validate_license_report_requires_notice_scan_receipt(tmp_path):
    record = dict(VALID_LICENSE_RECORD)
    record.pop("NoticeFileScan")
    path = tmp_path / "third-party-licenses-linux.json"
    _write_json(path, [record])
    with pytest.raises(ValueError, match="no bounded NOTICE scan receipt"):
        vra.validate_license_report(path)


def test_validate_license_report_requires_verified_notice_sources(tmp_path):
    record = dict(VALID_LICENSE_RECORD)
    record["NoticeFileScan"] = {
        "status": "verified-record-listed-notice-files",
        "recordEntries": 2,
        "matchedFiles": 1,
    }
    record["NoticeText"] = ["Verified third-party notice."]
    record["NoticeTextSources"] = [{
        "path": "pkg.dist-info/NOTICE",
        "sha256": "not-a-sha256",
        "recordHash": "sha256=YQ",
        "bytes": 12,
    }]
    path = tmp_path / "third-party-licenses-linux.json"
    _write_json(path, [record])
    with pytest.raises(ValueError, match="invalid NOTICE SHA-256"):
        vra.validate_license_report(path)


def test_validate_license_report_path_fields_rejected(tmp_path):
    record = dict(VALID_LICENSE_RECORD)
    record["LicenseFiles"] = ["LICENSE"]
    path = tmp_path / "third-party-licenses-linux.json"
    _write_json(path, [record])
    with pytest.raises(ValueError, match="suppressed path fields"):
        vra.validate_license_report(path)


def test_validate_license_report_notice_files_rejected(tmp_path):
    record = dict(VALID_LICENSE_RECORD)
    record["NoticeFiles"] = ["NOTICE"]
    path = tmp_path / "third-party-licenses-linux.json"
    _write_json(path, [record])
    with pytest.raises(ValueError, match="suppressed path fields"):
        vra.validate_license_report(path)


def test_validate_license_report_missing_text_non_apache(tmp_path):
    record = dict(VALID_LICENSE_RECORD)
    record["LicenseTexts"] = "UNKNOWN"
    record["License"] = "MIT"
    path = tmp_path / "third-party-licenses-linux.json"
    _write_json(path, [record])
    with pytest.raises(ValueError, match="missing verbatim license text"):
        vra.validate_license_report(path)


def test_validate_license_report_missing_text_apache_ok(tmp_path):
    record = dict(VALID_LICENSE_RECORD)
    record["LicenseTexts"] = "UNKNOWN"
    record["License"] = "Apache-2.0"
    path = tmp_path / "third-party-licenses-linux.json"
    _write_json(path, [record])
    vra.validate_license_report(path)  # Apache-2.0 fallback allowed


def test_validate_license_report_empty(tmp_path):
    path = tmp_path / "third-party-licenses-linux.json"
    _write_json(path, [])
    with pytest.raises(ValueError, match="empty or malformed"):
        vra.validate_license_report(path)


def test_validate_freeze_valid(tmp_path):
    path = tmp_path / "build-environment-linux.freeze.txt"
    path.write_text(VALID_FREEZE, encoding="utf-8")
    vra.validate_freeze(path)  # should not raise


def test_validate_freeze_empty(tmp_path):
    path = tmp_path / "build-environment-linux.freeze.txt"
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="missing or empty"):
        vra.validate_freeze(path)


def test_validate_freeze_no_pinned_records(tmp_path):
    path = tmp_path / "build-environment-linux.freeze.txt"
    path.write_text("pkg-a\npkg-b\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no pinned package records"):
        vra.validate_freeze(path)


def test_validate_release_directory_valid(tmp_path):
    for platform in ("linux", "windows"):
        _write_json(tmp_path / f"build-environment-{platform}.sbom.cdx.json", VALID_SBOM)
        (tmp_path / f"build-environment-{platform}.freeze.txt").write_text(VALID_FREEZE, encoding="utf-8")
        _write_json(tmp_path / f"third-party-licenses-{platform}.json", [VALID_LICENSE_RECORD])

    for architecture in ("amd64", "arm64"):
        _write_json(
            tmp_path / f"build-environment-macos-{architecture}.sbom.cdx.json",
            VALID_SBOM,
        )
        (tmp_path / f"build-environment-macos-{architecture}.freeze.txt").write_text(
            VALID_FREEZE, encoding="utf-8"
        )
        _write_json(
            tmp_path / f"third-party-licenses-macos-{architecture}.json",
            [VALID_LICENSE_RECORD],
        )

    vra.validate_release_directory(tmp_path)  # should not raise


def test_validate_release_directory_missing_sbom(tmp_path):
    with pytest.raises(ValueError, match="missing or empty"):
        vra.validate_release_directory(tmp_path)


def test_main_release_assets_valid(tmp_path, monkeypatch, capsys):
    for platform in ("linux", "windows"):
        _write_json(tmp_path / f"build-environment-{platform}.sbom.cdx.json", VALID_SBOM)
        (tmp_path / f"build-environment-{platform}.freeze.txt").write_text(VALID_FREEZE, encoding="utf-8")
        _write_json(tmp_path / f"third-party-licenses-{platform}.json", [VALID_LICENSE_RECORD])

    for architecture in ("amd64", "arm64"):
        _write_json(
            tmp_path / f"build-environment-macos-{architecture}.sbom.cdx.json",
            VALID_SBOM,
        )
        (tmp_path / f"build-environment-macos-{architecture}.freeze.txt").write_text(
            VALID_FREEZE, encoding="utf-8"
        )
        _write_json(
            tmp_path / f"third-party-licenses-macos-{architecture}.json",
            [VALID_LICENSE_RECORD],
        )

    assert vra.main([str(tmp_path)]) == 0
    assert "OK" in capsys.readouterr().out


def test_main_release_assets_invalid(tmp_path, monkeypatch, capsys):
    assert vra.main([str(tmp_path)]) == 1
    assert "ERROR:" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# install/build.py internals: run_builder and license report validation
# ---------------------------------------------------------------------------

def test_run_builder_unknown_target_returns_two(tmp_path, monkeypatch):
    root = tmp_path / "ocbrain"
    dist = root / "dist"
    dist.mkdir(parents=True)
    monkeypatch.setattr(BUILDER, "ROOT", root)
    monkeypatch.setattr(BUILDER, "DIST", dist)
    monkeypatch.setattr(BUILDER, "VERSION", "1.0.0")
    assert BUILDER.run_builder("no-such-target") == 2


def test_run_builder_failed_target_returns_one(tmp_path, monkeypatch):
    root = tmp_path / "ocbrain"
    dist = root / "dist"
    dist.mkdir(parents=True)
    monkeypatch.setattr(BUILDER, "ROOT", root)
    monkeypatch.setattr(BUILDER, "DIST", dist)
    monkeypatch.setattr(BUILDER, "VERSION", "1.0.0")

    def boom():
        raise RuntimeError("something broke")

    assert BUILDER.run_builder("binary", builders={"binary": boom}) == 1


def test_run_builder_all_success_returns_zero(tmp_path, monkeypatch):
    root = tmp_path / "ocbrain"
    dist = root / "dist"
    dist.mkdir(parents=True)
    monkeypatch.setattr(BUILDER, "ROOT", root)
    monkeypatch.setattr(BUILDER, "DIST", dist)
    monkeypatch.setattr(BUILDER, "VERSION", "1.0.0")
    assert BUILDER.run_builder("binary", builders={"binary": lambda: None}) == 0


def test_load_license_inventory_valid(tmp_path):
    report = tmp_path / "report.json"
    report.write_text(
        json.dumps(
            [
                {
                    "Name": "pkg-a",
                    "Version": "1.0",
                    "License": "MIT",
                    "LicenseTexts": ["MIT text"],
                }
            ]
        ),
        encoding="utf-8",
    )
    records = BUILDER._load_license_inventory(report)
    assert len(records) == 1
    assert records[0]["Name"] == "pkg-a"


def test_load_license_inventory_empty_raises(tmp_path):
    report = tmp_path / "report.json"
    report.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="empty or malformed"):
        BUILDER._load_license_inventory(report)


def test_load_license_inventory_missing_fields_raises(tmp_path):
    report = tmp_path / "report.json"
    report.write_text(
        json.dumps([{"Name": "pkg-a"}]), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="has no version"):
        BUILDER._load_license_inventory(report)


def test_load_license_inventory_unknown_license_raises(tmp_path):
    report = tmp_path / "report.json"
    report.write_text(
        json.dumps([{"Name": "pkg-a", "Version": "1.0", "License": "UNKNOWN"}]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="no identified license"):
        BUILDER._load_license_inventory(report)


def test_validate_license_text_coverage_apache_fallback_ok():
    records = [
        {"Name": "pkg-a", "Version": "1.0", "License": "Apache-2.0", "LicenseTexts": "UNKNOWN"},
        {"Name": "pkg-b", "Version": "2.0", "License": "MIT", "LicenseTexts": ["MIT text"]},
    ]
    # Should not raise: Apache-2.0 may fall back to Debian common-licenses.
    BUILDER._validate_license_text_coverage(records)


def test_validate_license_text_coverage_missing_text_raises():
    records = [
        {"Name": "pkg-a", "Version": "1.0", "License": "MIT", "LicenseTexts": "UNKNOWN"},
    ]
    with pytest.raises(ValueError, match="Missing verbatim license text"):
        BUILDER._validate_license_text_coverage(records)


def test_stage_pyinstaller_modules_copies_only_py_files(tmp_path, monkeypatch):
    root = tmp_path / "ocbrain"
    modules = root / "modules"
    modules.mkdir(parents=True)
    (modules / "base.py").write_bytes(b"# base\n")
    (modules / "helper.py").write_bytes(b"# helper\n")
    (modules / "data.bin").write_bytes(b"\x00\x01")
    (modules / "__pycache__").mkdir()
    (modules / "__pycache__" / "base.cpython-312.pyc").write_bytes(b"\x00")
    (modules / "knowledge.db").write_bytes(b"db")
    (modules / "weights").mkdir()
    (modules / "weights" / "model.bin").write_bytes(b"\x00")

    monkeypatch.setattr(BUILDER, "ROOT", root)

    dest = tmp_path / "staged"
    result = BUILDER.stage_pyinstaller_modules(dest)

    assert (result / "base.py").is_file()
    assert (result / "helper.py").is_file()
    assert not (result / "data.bin").exists()
    assert not (result / "__pycache__").exists()
    assert not (result / "knowledge.db").exists()
    assert not (result / "weights").exists()


def test_stage_pyinstaller_modules_rejects_symlink(tmp_path, monkeypatch):
    root = tmp_path / "ocbrain"
    modules = root / "modules"
    modules.mkdir(parents=True)
    real = tmp_path / "real.py"
    real.write_bytes(b"# real\n")
    (modules / "link.py").symlink_to(real)

    monkeypatch.setattr(BUILDER, "ROOT", root)

    dest = tmp_path / "staged"
    with pytest.raises(RuntimeError, match="symlinked module source"):
        BUILDER.stage_pyinstaller_modules(dest)


def test_stage_pyinstaller_modules_missing_source_raises(tmp_path, monkeypatch):
    root = tmp_path / "ocbrain"
    # No modules/ directory under ROOT.
    monkeypatch.setattr(BUILDER, "ROOT", root)

    dest = tmp_path / "staged"
    with pytest.raises(FileNotFoundError, match="modules source directory is missing"):
        BUILDER.stage_pyinstaller_modules(dest)
