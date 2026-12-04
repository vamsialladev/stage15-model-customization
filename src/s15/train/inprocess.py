"""An in-process arm (greedy generation with transformers) and the adapter merge. Torch needed.

On the GPU pod, B and C are served by vLLM (`arms/openai_compat.py`); this arm is for the CPU smoke test and for a
fallback when a server will not start. Both use the model's own chat template and greedy decoding.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import torch

from s15.arms import Completion


class InProcessArm:
    def __init__(self, name: str, model: Any, tokenizer: Any, model_label: str) -> None:
        self.name = name
        self.model = model_label
        self.provider = "transformers"
        self._model = model.eval()
        self._tok = tokenizer

    def worst_case_usd(self, messages: list[dict[str, str]], max_tokens: int) -> float:
        return 0.0

    @torch.no_grad()
    def complete(self, messages: list[dict[str, str]], max_tokens: int) -> Completion:
        prompt = self._tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        ids = self._tok(prompt, return_tensors="pt", add_special_tokens=False)
        device = next(self._model.parameters()).device
        ids = {k: v.to(device) for k, v in ids.items()}
        start = time.perf_counter()
        out = self._model.generate(
            **ids,
            max_new_tokens=max_tokens,
            do_sample=False,
            eos_token_id=self._tok.eos_token_id,
            pad_token_id=self._tok.pad_token_id,
        )
        latency = time.perf_counter() - start
        new = out[0, ids["input_ids"].shape[1] :]
        text = self._tok.decode(new, skip_special_tokens=True)
        finish = "stop" if len(new) and int(new[-1]) == self._tok.eos_token_id else "length"
        return Completion(text.strip(), int(ids["input_ids"].shape[1]), len(new), latency, finish)

    def cost(self, c: Completion) -> float:
        return 0.0


def merge(base: Any, adapter_dir: Path, out_dir: Path) -> Path:
    """Merge a LoRA adapter into its base and save the merged model (arm D's input)."""
    from peft import PeftModel

    merged = PeftModel.from_pretrained(base, str(adapter_dir)).merge_and_unload()
    out_dir.mkdir(parents=True, exist_ok=True)
    merged.save_pretrained(out_dir)
    return out_dir
