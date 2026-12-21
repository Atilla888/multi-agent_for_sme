"""The team's trained router: XLM-RoBERTa base fine-tuned on the shop's labelled messages.

The model is trained outside the platform (notebook platform/var/router/router_xlmr.ipynb) as a
multi-label classifier over the customer classes, calibrated with one temperature, and exported
to ONNX with int8 weights so it runs on the server's CPU in milliseconds. The folder holds
model.onnx, tokenizer.json and router_config.json (labels, temperature, max_length, test report).

Owner messages are not part of its training data: the only owner agent that exists is
Analytics, so an owner message gets Analytics = 1.0 and the router is not asked.
"""

import json
import os
import time
from pathlib import Path
from typing import Any

import numpy as np

from platform_backend.orchestration.router import RouteClass, RouterInput, RouterResult, SenderRole

_LABEL_CLASS = {
    "CONSULTANT": RouteClass.CONSULTANT,
    "SUPPORT": RouteClass.SUPPORT,
    "HUMAN": RouteClass.HUMAN,
}


class XLMRRouter:
    def __init__(self, model_dir: Path) -> None:
        import onnxruntime
        from tokenizers import Tokenizer

        config: dict[str, Any] = json.loads(
            (model_dir / "router_config.json").read_text(encoding="utf-8")
        )
        self._labels = [_LABEL_CLASS[name] for name in config["labels"]]
        self._temperature = float(config["temperature"])
        self._tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self._tokenizer.enable_truncation(int(config.get("max_length", 96)))
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = int(os.environ.get("ROUTER_THREADS", "2"))
        self._session = onnxruntime.InferenceSession(
            str(model_dir / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )
        self.router_id = (
            f"xlmr:{config.get('base_model', 'xlm-roberta-base')}:{config.get('trained_at', '')}"
        )
        self.report: dict[str, Any] = config.get("report", {})

    def logits(self, text: str) -> np.ndarray:
        encoding = self._tokenizer.encode(text)
        ids = np.array([encoding.ids], dtype=np.int64)
        mask = np.array([encoding.attention_mask], dtype=np.int64)
        return self._session.run(None, {"input_ids": ids, "attention_mask": mask})[0][0]

    def classify(self, request: RouterInput) -> RouterResult:
        started = time.monotonic()
        if request.sender is SenderRole.OWNER:
            probabilities = {item: 0.0 for item in RouteClass}
            probabilities[RouteClass.ANALYTICS] = 1.0
            return RouterResult(probabilities, self.router_id, (time.monotonic() - started) * 1000)
        # An answer to the router's clarifying question is classified with the question's
        # message before it, so "43 размер" after "есть такие?" still reads as a product task.
        text = request.message
        if request.previous_message:
            text = f"{request.previous_message} {request.message}"
        scaled = self.logits(text) / self._temperature
        sigmoid = 1.0 / (1.0 + np.exp(-scaled))
        probabilities = {item: 0.0 for item in RouteClass}
        for item, value in zip(self._labels, sigmoid, strict=True):
            probabilities[item] = float(value)
        return RouterResult(probabilities, self.router_id, (time.monotonic() - started) * 1000)


def router_model_dir() -> Path | None:
    """ROUTER_MODEL_DIR when it holds a trained model, else None."""
    value = os.environ.get("ROUTER_MODEL_DIR", "").strip()
    if not value:
        return None
    folder = Path(value)
    return (
        folder
        if (folder / "model.onnx").is_file() and (folder / "router_config.json").is_file()
        else None
    )
