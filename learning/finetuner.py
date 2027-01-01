"""
learning/finetuner.py — LoRA fine-tuning via Unsloth (QLoRA, ~6 GB VRAM).
Runs only when enough training pairs exist and training is enabled.
"""
from datetime import datetime, timezone
from pathlib import Path
import tomllib
from core.config import config
from core.module_paths import module_child
from core.runtime.paths import MODULES_DIR, PROJECT_ROOT


def _load_finetuning_model_id() -> str:
    """Load the pinned fine-tuning model ID from the model manifest."""
    manifest_path = PROJECT_ROOT / "config" / "models_manifest.toml"
    if not manifest_path.is_file():
        # Fallback to a known-good Unsloth repo if manifest is missing
        print("[finetuner] WARNING: Model manifest not found, using default Unsloth Mistral 7B")
        return "unsloth/mistral-7b-bnb-4bit"
    try:
        with manifest_path.open("rb") as f:
            manifest = tomllib.load(f)
        repo_id = manifest.get("finetuning", {}).get("mistral_7b_bnb_4bit", {}).get("repo_id")
        if repo_id and isinstance(repo_id, str):
            return repo_id
    except Exception as exc:
        print(f"[finetuner] WARNING: Failed to load model manifest: {exc}")
    return "unsloth/mistral-7b-bnb-4bit"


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

    # Use pinned fine-tuning model from manifest (Unsloth HF repo ID)
    # The base_model in module state (Ollama tag) is not used for fine-tuning.
    base_model = _load_finetuning_model_id()

    try:
        from unsloth import FastLanguageModel
        from trl import SFTTrainer
        from transformers import TrainingArguments
        from datasets import load_dataset

        print(f"[finetuner] Loading base model: {base_model}")
        model, tokenizer = FastLanguageModel.from_pretrained(
            model_name=base_model,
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

        # Update counters from the current persisted/in-memory module state.
        # Do not rely on a stale or undefined local snapshot after the training run.
        current_state = config.get_module_state(module_name)
        current_train_pairs = current_state.get("train_pairs", 0)
        if isinstance(current_train_pairs, bool) or not isinstance(current_train_pairs, int) or current_train_pairs < 0:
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
        print("[finetuner] Unsloth not installed — skipping fine-tuning.")
        return None
    except Exception as e:
        print(f"[finetuner] Training failed for {module_name}: {e}")
        return None


def _count_lines(path: Path) -> int:
    try:
        with open(path) as f:
            return sum(1 for _ in f)
    except Exception:
        return 0
