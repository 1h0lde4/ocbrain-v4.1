"""Regression tests for the optional fine-tuning path."""

from __future__ import annotations

import sys
import types
from datetime import datetime
from pathlib import Path

from learning import finetuner


def _fake_module(name: str, **attributes):
    module = types.ModuleType(name)
    for key, value in attributes.items():
        setattr(module, key, value)
    return module


def test_train_updates_existing_module_state_after_success(monkeypatch, tmp_path):
    module_name = "coding"
    data_path = tmp_path / "training.jsonl"
    data_path.write_text('{"output":"one"}\n{"output":"two"}\n{"output":"three"}\n', encoding="utf-8")

    calls: dict[str, object] = {}

    class FakeModel:
        def save_pretrained(self, path):
            calls["model_saved_to"] = Path(path)

    class FakeTokenizer:
        def save_pretrained(self, path):
            calls["tokenizer_saved_to"] = Path(path)

    fake_model = FakeModel()
    fake_tokenizer = FakeTokenizer()

    class FakeFastLanguageModel:
        @staticmethod
        def from_pretrained(**kwargs):
            calls["model_load_kwargs"] = kwargs
            return fake_model, fake_tokenizer

        @staticmethod
        def get_peft_model(model, **kwargs):
            calls["peft_kwargs"] = kwargs
            return model

    class FakeTrainer:
        def __init__(self, **kwargs):
            calls["trainer_kwargs"] = kwargs

        def train(self):
            calls["trained"] = True

    monkeypatch.setitem(
        sys.modules,
        "unsloth",
        _fake_module("unsloth", FastLanguageModel=FakeFastLanguageModel),
    )
    monkeypatch.setitem(
        sys.modules,
        "trl",
        _fake_module("trl", SFTTrainer=FakeTrainer),
    )
    monkeypatch.setitem(
        sys.modules,
        "transformers",
        _fake_module("transformers", TrainingArguments=lambda **kwargs: kwargs),
    )
    monkeypatch.setitem(
        sys.modules,
        "datasets",
        _fake_module("datasets", load_dataset=lambda *args, **kwargs: {"rows": 3}),
    )

    monkeypatch.setattr(finetuner.config, "get", lambda key, default=None: True)
    monkeypatch.setattr(finetuner, "_load_finetuning_model", lambda: ("test/model", "a" * 40))
    monkeypatch.setattr(
        finetuner,
        "module_child",
        lambda root, name: tmp_path / name,
    )

    current_state = {"train_pairs": 7}
    monkeypatch.setattr(
        finetuner.config,
        "get_module_state",
        lambda name: dict(current_state),
    )
    state_updates: list[tuple[str, str, object]] = []

    def record_state(module, key, value):
        state_updates.append((module, key, value))
        current_state[key] = value

    monkeypatch.setattr(finetuner.config, "set_module_state", record_state)

    pending = finetuner.train(module_name, data_path)

    expected_pending = tmp_path / module_name / "weights" / "pending"
    assert pending == expected_pending
    assert expected_pending.is_dir()
    assert calls["trained"] is True
    assert calls["model_load_kwargs"]["model_name"] == "test/model"
    assert calls["model_load_kwargs"]["revision"] == "a" * 40
    assert calls["model_saved_to"] == expected_pending
    assert calls["tokenizer_saved_to"] == expected_pending
    assert ("coding", "train_pairs", 10) in state_updates

    last_trained = next(value for module, key, value in state_updates if key == "last_trained")
    parsed_timestamp = datetime.fromisoformat(last_trained)
    assert parsed_timestamp.tzinfo is not None


def test_train_returns_without_importing_training_stack_when_disabled(monkeypatch, tmp_path):
    monkeypatch.setattr(finetuner.config, "get", lambda key, default=None: False)
    monkeypatch.setattr(
        finetuner,
        "module_child",
        lambda root, name: tmp_path / name,
    )

    assert finetuner.train("coding", tmp_path / "missing.jsonl") is None
    assert not (tmp_path / "coding").exists()



def test_load_finetuning_model_requires_immutable_commit_revision(monkeypatch, tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "models_manifest.toml").write_text(
        '[finetuning.mistral_7b_bnb_4bit]\n'
        'repo_id = "test/model"\n'
        'revision = "main"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(finetuner, "PROJECT_ROOT", tmp_path)

    import pytest

    with pytest.raises(ValueError, match="full 40-character lowercase commit SHA"):
        finetuner._load_finetuning_model()


def test_load_finetuning_model_reads_repository_and_revision(monkeypatch, tmp_path):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    revision = "0123456789abcdef0123456789abcdef01234567"
    (config_dir / "models_manifest.toml").write_text(
        '[finetuning.mistral_7b_bnb_4bit]\n'
        'repo_id = "test/model"\n'
        f'revision = "{revision}"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(finetuner, "PROJECT_ROOT", tmp_path)

    assert finetuner._load_finetuning_model() == ("test/model", revision)
