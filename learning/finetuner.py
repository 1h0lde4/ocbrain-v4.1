"""
learning/finetuner.py — LoRA fine-tuning via Unsloth (QLoRA, ~6 GB VRAM).
Runs only when enough training pairs exist and training is enabled.
"""
from datetime import datetime, timezone
from pathlib import Path
import re
import tomllib

from core.config import config
from core.model_manifest import MODEL_MANIFEST_PATH
from core.module_paths import module_child
from core.runtime.paths import MODULES_DIR


_COMMIT_REVISION = re.compile(r"^[0-9a-f]{40}$")


def _load_finetuning_model() -> tuple[str, str]:
    """Load the fine-tuning repository and immutable revision from the manifest.

    Fine-tuning must not silently fall back to a mutable model tag or branch:
    the manifest is the source of truth for both the repository and revision.
    """
    manifest_path = MODEL_MANIFEST_PATH
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Fine-tuning model manifest not found: {manifest_path}")

    with manifest_path.open("rb") as manifest_file:
        manifest = tomllib.load(manifest_file)

    entry = manifest.get("finetuning", {}).get("mistral_7b_bnb_4bit")
    if not isinstance(entry, dict):
        raise ValueError("models_manifest.toml is missing [finetuning.mistral_7b_bnb_4bit]")

    repo_id = entry.get("repo_id")
    revision = entry.get("revision")
    if not isinstance(repo_id, str) or not repo_id.strip():
        raise ValueError("Fine-tuning manifest repo_id must be a non-empty string")
    if not isinstance(revision, str) or not _COMMIT_REVISION.fullmatch(revision):
        raise ValueError(
            "Fine-tuning manifest revision must be a full 40-character lowercase commit SHA"
        )

    return repo_id, revision


def train(module_name: str, data_path: Path) -> Path | None:
    """
    Fine-tune a LoRA adapter for the given module.
    Returns path to pending weights dir, or None on failure.
    """
    if not config.get("learning.training_enabled", True):
        print("[finetuner] Training disabled in settings.")
        return None

    pending = module_child(MODULES_DIR, module_name) / "weights" / "pending"
    pending.mkdir(parents=True, exist_ok=True)

    try:
        # Use the exact repository revision declared in the model manifest.
        # The module's base_model field is an Ollama runtime identifier and is
        # intentionally not used by this Hugging Face fine-tuning loader.
        base_model, model_revision = _load_finetuning_model()

        from unsloth import FastLanguageModel
        from trl import SFTTrainer
        from transformers import TrainingArguments
        from datasets import load_dataset

        print(f"[finetuner] Loading base model: {base_model}@{model_revision}")
        model, tokenizer = FastLanguageModel.from_pretrained(
            model_name=base_model,
            revision=model_revision,
            max_seq_length=2048,
            load_in_4bit=True,    # QLoRA — halves VRAM usage
            dtype=None,           # auto-detect
        )

        model = FastLanguageModel.get_peft_model(
            model,
            r=16,
            lora_alpha=32,
            target_modules=["q_proj", "v_proj"],
            lora_dropout=0.05,
            bias="none",
            use_gradient_checkpointing=True,
        )

        dataset = load_dataset("json", data_files=str(data_path), split="train")

        trainer = SFTTrainer(
            model=model,
            tokenizer=tokenizer,
            train_dataset=dataset,
            dataset_text_field="output",
            max_seq_length=2048,
            args=TrainingArguments(
                per_device_train_batch_size=4,
                gradient_accumulation_steps=4,
                num_train_epochs=1,
                max_steps=200,
                learning_rate=2e-4,
                fp16=True,
                logging_steps=10,
                output_dir=str(pending),
                save_strategy="no",
            ),
        )

        print(f"[finetuner] Training {module_name}...")
        trainer.train()
        model.save_pretrained(str(pending))
        tokenizer.save_pretrained(str(pending))
        print(f"[finetuner] {module_name} weights saved to {pending}")

        # Update counters from the current module state, not an undefined or
        # stale local snapshot. Persist an explicit timezone-aware UTC value.
        current_state = config.get_module_state(module_name)
        current_train_pairs = current_state.get("train_pairs", 0)
        if (
            isinstance(current_train_pairs, bool)
            or not isinstance(current_train_pairs, int)
            or current_train_pairs < 0
        ):
            raise ValueError(
                f"Invalid train_pairs state for {module_name!r}: {current_train_pairs!r}"
            )
        config.set_module_state(
            module_name, "train_pairs",
            current_train_pairs + _count_lines(data_path)
        )
        config.set_module_state(
            module_name, "last_trained",
            datetime.now(timezone.utc).isoformat()
        )
        return pending

    except ImportError:
        print("[finetuner] Training dependencies are not installed — skipping fine-tuning.")
        return None
    except Exception as exc:
        print(f"[finetuner] Training failed for {module_name}: {exc}")
        return None


def _count_lines(path: Path) -> int:
    try:
        with open(path, encoding="utf-8") as data_file:
            return sum(1 for _ in data_file)
    except OSError:
        return 0
