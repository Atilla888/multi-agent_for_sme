"""Routing mode of the live channel inbox (note §1.4).

CHANNEL_ROUTING_MODE = SINGLE | STATIC | ADAPTIVE (default ADAPTIVE). In the routed modes the
same router and thresholds as the evaluation bench pick the agent for each customer message.
The router is the team's XLM-RoBERTa model when ROUTER_MODEL_DIR holds one (ROUTER_KIND=prompted
forces the prompted LLM router instead).
"""

import logging
import os
from typing import Any

from platform_backend.agents.provider import provider_from_environment
from platform_backend.orchestration.policy import Mode, Thresholds
from platform_backend.orchestration.router import LLMPromptRouter
from platform_backend.orchestration.xlmr_router import XLMRRouter, router_model_dir

log = logging.getLogger(__name__)


def live_routing() -> dict[str, Any]:
    """Keyword arguments for ChannelInbox; empty means the keyword route (SINGLE)."""
    name = os.environ.get("CHANNEL_ROUTING_MODE", "ADAPTIVE").strip().upper()
    if name not in Mode.__members__:
        log.warning("Unknown CHANNEL_ROUTING_MODE; live chats use SINGLE")
        return {}
    mode = Mode[name]
    if mode is Mode.SINGLE:
        return {}
    try:
        model_dir = (
            router_model_dir() if os.environ.get("ROUTER_KIND", "").lower() != "prompted" else None
        )
        router = (
            XLMRRouter(model_dir) if model_dir else LLMPromptRouter(provider_from_environment())
        )
        log.warning("Live chats are routed by %s", router.router_id)
        thresholds = Thresholds.from_environment()
    except Exception:  # noqa: BLE001 - a missing router must never stop the inbox
        log.warning("Router is not available; live chats use SINGLE")
        return {}
    return {"mode": mode, "router": router, "thresholds": thresholds}
