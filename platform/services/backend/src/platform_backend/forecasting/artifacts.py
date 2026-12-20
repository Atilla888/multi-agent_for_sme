"""Trained models on disk: ``<root>/<business_id>/<model_version>/{model.json,manifest.json}``.

The manifest carries everything prediction needs besides recent sales: groups, product shares,
calendar, backtest metrics, interval quantiles and the status (VALIDATED or CANDIDATE).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

DEFAULT_ROOT = Path(__file__).resolve().parents[5] / "var" / "forecast_models"


def model_root() -> Path:
    return Path(os.environ.get("FORECAST_MODEL_DIR", "") or DEFAULT_ROOT)


@dataclass(frozen=True)
class StoredModel:
    path: Path
    manifest: dict[str, Any]

    def booster(self) -> Any:
        import xgboost

        booster = xgboost.Booster()
        booster.load_model(self.path / "model.json")
        return booster


def save(root: Path, business_id: UUID, version: str, model: Any, manifest: dict[str, Any]) -> Path:
    path = root / str(business_id) / version
    path.mkdir(parents=True, exist_ok=False)
    model.save_model(path / "model.json")
    (path / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


def latest_validated(root: Path, business_id: UUID) -> StoredModel | None:
    folder = root / str(business_id)
    if not folder.is_dir():
        return None
    best: StoredModel | None = None
    for candidate in folder.iterdir():
        manifest_file = candidate / "manifest.json"
        if not (manifest_file.is_file() and (candidate / "model.json").is_file()):
            continue
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        if manifest.get("status") != "VALIDATED" or manifest.get("business_id") != str(business_id):
            continue
        if best is None or manifest["created_at"] > best.manifest["created_at"]:
            best = StoredModel(candidate, manifest)
    return best
