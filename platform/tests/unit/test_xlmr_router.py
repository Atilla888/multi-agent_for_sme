import numpy as np

from platform_backend.orchestration.router import RouteClass, RouterInput, SenderRole
from platform_backend.orchestration.xlmr_router import XLMRRouter, router_model_dir


def _router(logits, temperature=2.0):
    router = object.__new__(XLMRRouter)
    router._labels = [RouteClass.CONSULTANT, RouteClass.SUPPORT, RouteClass.HUMAN]
    router._temperature = temperature
    router.router_id = "xlmr:test"
    seen = []

    def fake(text):
        seen.append(text)
        return np.array(logits, dtype=float)

    router.logits = fake
    return router, seen


def test_customer_probabilities_are_temperature_scaled_sigmoids():
    router, _ = _router([4.0, 0.0, -4.0])
    result = router.classify(RouterInput("Есть Air Force 43?", SenderRole.CUSTOMER))
    assert abs(result.probabilities[RouteClass.CONSULTANT] - 1 / (1 + np.exp(-2.0))) < 1e-9
    assert result.probabilities[RouteClass.SUPPORT] == 0.5
    assert result.probabilities[RouteClass.ANALYTICS] == 0.0
    assert result.router_id == "xlmr:test"


def test_clarification_answer_is_read_with_the_previous_message():
    router, seen = _router([0.0, 0.0, 0.0])
    router.classify(RouterInput("43 размер", SenderRole.CUSTOMER, previous_message="Есть такие?"))
    assert seen == ["Есть такие? 43 размер"]


def test_owner_messages_go_to_analytics_without_the_model():
    router, seen = _router([0.0, 0.0, 0.0])
    result = router.classify(RouterInput("Сколько продали?", SenderRole.OWNER))
    assert result.probabilities[RouteClass.ANALYTICS] == 1.0 and not seen


def test_model_dir_needs_the_model_files(tmp_path, monkeypatch):
    monkeypatch.setenv("ROUTER_MODEL_DIR", str(tmp_path))
    assert router_model_dir() is None
    (tmp_path / "model.onnx").write_bytes(b"x")
    (tmp_path / "router_config.json").write_text("{}")
    assert router_model_dir() == tmp_path
