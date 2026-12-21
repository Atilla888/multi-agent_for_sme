"""Builds the channel services from the environment; nothing here runs at import time.

Every messenger is a ChannelAdapter feeding the same ChannelInbox. An endpoint pairs the
two; the webhook router and the staff inbox look endpoints up by slug or channel name.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol

from platform_backend.agents.provider import provider_from_environment
from platform_backend.agents.runtime import SpecialistAgent, make_specialists
from platform_backend.brain.service import BusinessBrain
from platform_backend.brain.sources import KnowledgeProvider
from platform_backend.channels.base import ChannelAdapter, ChannelSender
from platform_backend.channels.generic import GenericWebhookAdapter, load_configs
from platform_backend.channels.inbox import ChannelInbox
from platform_backend.channels.instagram import InstagramAdapter, InstagramSettings
from platform_backend.channels.routing import live_routing
from platform_backend.channels.telegram import TelegramAdapter, TelegramSettings
from platform_backend.channels.whatsapp import WhatsAppAdapter, WhatsAppSettings
from platform_backend.domain.context import AgentRole
from platform_backend.infrastructure.settings import Settings
from platform_backend.knowledge.embedding import LocalFastEmbed
from platform_backend.knowledge.service import KnowledgeContextProvider, KnowledgeService
from platform_backend.knowledge.storage import S3PrivateStore
from platform_backend.repositories.postgres import PostgresDatabase
from platform_backend.tools.executor import ToolExecutor, ToolLimits
from platform_backend.tools.ports import ForecastServicePort


class Endpoint(Protocol):
    @property
    def adapter(self) -> ChannelAdapter: ...

    @property
    def inbox(self) -> Any:
        """A ChannelInbox, or anything with its handle/record_status methods (tests)."""
        ...


@dataclass(frozen=True)
class ChannelEndpoint:
    adapter: ChannelAdapter
    inbox: ChannelInbox


@dataclass(frozen=True)
class ChannelServices:
    """The WhatsApp endpoint; kept under this name for app.state and existing callers."""

    settings: WhatsAppSettings
    inbox: ChannelInbox

    @property
    def adapter(self) -> WhatsAppAdapter:
        return WhatsAppAdapter(self.settings)


@dataclass(frozen=True)
class TelegramServices:
    """The Telegram endpoint; kept under this name for app.state and existing callers."""

    settings: TelegramSettings
    inbox: ChannelInbox

    @property
    def adapter(self) -> TelegramAdapter:
        return TelegramAdapter(self.settings)


def _knowledge_provider(database: PostgresDatabase) -> KnowledgeProvider | None:
    endpoint = os.environ.get("S3_ENDPOINT_URL", "").strip()
    access_key = os.environ.get("S3_ACCESS_KEY_ID", "").strip()
    secret_key = os.environ.get("S3_SECRET_ACCESS_KEY", "").strip()
    bucket = os.environ.get("S3_BUCKET", "").strip()
    if not (endpoint and access_key and secret_key and bucket):
        return None
    store = S3PrivateStore(endpoint, access_key, secret_key, bucket)
    return KnowledgeContextProvider(KnowledgeService(database, store, LocalFastEmbed()))


def _forecast_service(database: PostgresDatabase) -> ForecastServicePort | None:
    """The trained-model forecast when xgboost is installed; else the MODEL_NOT_READY default."""
    try:
        import xgboost  # noqa: F401
    except ImportError:
        return None
    from platform_backend.forecasting.service import ArtifactForecastService, database_history

    return ArtifactForecastService(database_history(database))


def tool_executor(database: PostgresDatabase) -> ToolExecutor:
    """The tool executor every agent uses, with the forecast model when it is installed."""
    signing_key = os.environ.get("TOOL_CURSOR_SIGNING_KEY", "").encode("utf-8") or os.urandom(32)
    return ToolExecutor(
        database,
        cursor_signing_key=signing_key,
        limits=ToolLimits(
            max_forecast_horizon=int(os.environ.get("TOOL_MAX_FORECAST_HORIZON", "14"))
        ),
        forecast=_forecast_service(database),
    )


def business_brain(database: PostgresDatabase) -> BusinessBrain:
    return BusinessBrain(
        database,
        knowledge=_knowledge_provider(database),
        forecast_ready=_forecast_service(database) is not None,
    )


def _specialists(database: PostgresDatabase) -> dict[AgentRole, SpecialistAgent]:
    brain = business_brain(database)
    return make_specialists(provider_from_environment(), brain, tool_executor(database))


def _run_timeout() -> int:
    return int(os.environ.get("CHANNEL_RUN_TIMEOUT_SECONDS", "60"))


def _inbox(adapter: ChannelAdapter, sender: ChannelSender | None = None) -> ChannelInbox:
    database = PostgresDatabase(Settings.model_validate({}).database_url)
    return ChannelInbox(
        database,
        _specialists(database),
        sender if sender is not None else adapter.build_sender(),
        business_id=adapter.business_id,
        channel=adapter.channel,
        run_timeout_seconds=_run_timeout(),
        **live_routing(),
    )


def build_channel_services() -> ChannelServices:
    whatsapp = WhatsAppSettings.model_validate({})
    return ChannelServices(whatsapp, _inbox(WhatsAppAdapter(whatsapp)))


def build_telegram_services() -> TelegramServices:
    telegram = TelegramSettings.model_validate({})
    return TelegramServices(telegram, _inbox(TelegramAdapter(telegram)))


def build_instagram_endpoint() -> ChannelEndpoint:
    adapter = InstagramAdapter(InstagramSettings.model_validate({}))
    return ChannelEndpoint(adapter, _inbox(adapter))


@lru_cache(maxsize=1)
def configured_channel_services() -> ChannelServices:
    return build_channel_services()


@lru_cache(maxsize=1)
def configured_telegram_services() -> TelegramServices:
    return build_telegram_services()


@lru_cache(maxsize=1)
def configured_instagram_endpoint() -> ChannelEndpoint:
    return build_instagram_endpoint()


@lru_cache(maxsize=1)
def generic_adapters() -> dict[str, GenericWebhookAdapter]:
    """Config-defined messengers by slug. Raises ValueError when the config is invalid."""
    return {slug: GenericWebhookAdapter(config) for slug, config in load_configs().items()}


@lru_cache(maxsize=32)
def configured_generic_endpoint(slug: str) -> ChannelEndpoint:
    adapter = generic_adapters()[slug]
    adapter.check_environment()
    return ChannelEndpoint(adapter, _inbox(adapter))


# Built-in messengers: slug -> (channel name, app.state attribute, environment builder).
BUILTIN: dict[str, tuple[str, str, Callable[[], Endpoint]]] = {
    "whatsapp": ("WHATSAPP", "channel_services", configured_channel_services),
    "telegram": ("TELEGRAM", "telegram_services", configured_telegram_services),
    "instagram": ("INSTAGRAM", "instagram_services", configured_instagram_endpoint),
}


class UnknownChannel(LookupError):
    """No adapter exists for this slug or channel name."""


def _generic_slugs() -> dict[str, str]:
    """Generic channel name -> slug; empty when the config is invalid (logged elsewhere)."""
    try:
        return {adapter.channel: slug for slug, adapter in generic_adapters().items()}
    except (OSError, ValueError):
        return {}


def endpoint_for_slug(state: Any, slug: str) -> Endpoint:
    """The endpoint serving /webhooks/<slug>.

    Looks in app.state first (tests and embedders wire endpoints there), then builds from
    the environment. Raises UnknownChannel for a slug no adapter serves and ValueError
    (or OSError for an unreadable config file) when the channel is not configured.
    """
    wired = getattr(state, "channels", None) or {}
    if slug in wired:
        return wired[slug]  # type: ignore[no-any-return]
    if slug in BUILTIN:
        _, attribute, build = BUILTIN[slug]
        configured = getattr(state, attribute, None)
        if configured is not None:
            return configured  # type: ignore[no-any-return]
        return build()
    if slug not in generic_adapters():
        raise UnknownChannel(slug)
    return configured_generic_endpoint(slug)


def slug_for_channel(state: Any, channel: str) -> str | None:
    """The slug of the adapter that owns a stored channel name, if any (WEB has none)."""
    for slug, endpoint in (getattr(state, "channels", None) or {}).items():
        if endpoint.adapter.channel == channel:
            return str(slug)
    for slug, (name, _, _) in BUILTIN.items():
        if name == channel:
            return slug
    return _generic_slugs().get(channel)


def _environment_adapter(slug: str) -> ChannelAdapter:
    if slug == "whatsapp":
        return WhatsAppAdapter(WhatsAppSettings.model_validate({}))
    if slug == "telegram":
        return TelegramAdapter(TelegramSettings.model_validate({}))
    if slug == "instagram":
        return InstagramAdapter(InstagramSettings.model_validate({}))
    adapter = generic_adapters()[slug]
    adapter.check_environment()
    return adapter


_environment_senders: dict[str, ChannelSender] = {}


def sender_for_channel(state: Any, channel: str) -> ChannelSender | None:
    """The outbound client for a stored channel name; None when no adapter owns it.

    Prefers the sender of an endpoint wired into app.state; otherwise builds only the
    client from the environment, so staff replies work without the agent stack. Raises
    ValueError (or OSError) when the adapter exists but is not configured.
    """
    slug = slug_for_channel(state, channel)
    if slug is None:
        return None
    wired = (getattr(state, "channels", None) or {}).get(slug)
    if wired is None and slug in BUILTIN:
        wired = getattr(state, BUILTIN[slug][1], None)
    if wired is not None:
        return wired.inbox._sender  # type: ignore[no-any-return]
    if slug not in _environment_senders:
        _environment_senders[slug] = _environment_adapter(slug).build_sender()
    return _environment_senders[slug]
