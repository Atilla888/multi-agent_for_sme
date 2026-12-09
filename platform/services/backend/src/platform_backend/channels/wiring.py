"""Builds the channel services from the environment; nothing here runs at import time."""

import os
from dataclasses import dataclass
from functools import lru_cache

from platform_backend.agents.provider import provider_from_environment
from platform_backend.agents.runtime import SpecialistAgent, make_specialists
from platform_backend.brain.service import BusinessBrain
from platform_backend.brain.sources import KnowledgeProvider
from platform_backend.channels.inbox import ChannelInbox
from platform_backend.channels.telegram import CHANNEL as TELEGRAM_CHANNEL
from platform_backend.channels.telegram import TelegramClient, TelegramSettings
from platform_backend.channels.whatsapp import CHANNEL, WhatsAppClient, WhatsAppSettings
from platform_backend.domain.context import AgentRole
from platform_backend.infrastructure.settings import Settings
from platform_backend.knowledge.embedding import LocalFastEmbed
from platform_backend.knowledge.service import KnowledgeContextProvider, KnowledgeService
from platform_backend.knowledge.storage import MinioPrivateStore
from platform_backend.repositories.postgres import PostgresDatabase
from platform_backend.tools.executor import ToolExecutor, ToolLimits


@dataclass(frozen=True)
class ChannelServices:
    settings: WhatsAppSettings
    inbox: ChannelInbox


@dataclass(frozen=True)
class TelegramServices:
    settings: TelegramSettings
    inbox: ChannelInbox


def _knowledge_provider(database: PostgresDatabase) -> KnowledgeProvider | None:
    endpoint = os.environ.get("MINIO_ENDPOINT", "").strip()
    user = os.environ.get("MINIO_APP_USER", "").strip()
    password = os.environ.get("MINIO_APP_PASSWORD", "").strip()
    bucket = os.environ.get("MINIO_APP_BUCKET", "").strip()
    if not (endpoint and user and password and bucket):
        return None
    store = MinioPrivateStore(
        endpoint=endpoint,
        access_key=user,
        secret_key=password,
        bucket=bucket,
        secure=os.environ.get("MINIO_SECURE", "false").lower() == "true",
    )
    return KnowledgeContextProvider(KnowledgeService(database, store, LocalFastEmbed()))


def _specialists(database: PostgresDatabase) -> dict[AgentRole, SpecialistAgent]:
    signing_key = os.environ.get("TOOL_CURSOR_SIGNING_KEY", "").encode("utf-8") or os.urandom(32)
    executor = ToolExecutor(
        database,
        cursor_signing_key=signing_key,
        limits=ToolLimits(
            max_forecast_horizon=int(os.environ.get("TOOL_MAX_FORECAST_HORIZON", "30"))
        ),
    )
    brain = BusinessBrain(database, knowledge=_knowledge_provider(database))
    return make_specialists(provider_from_environment(), brain, executor)


def _run_timeout() -> int:
    return int(os.environ.get("CHANNEL_RUN_TIMEOUT_SECONDS", "60"))


def build_channel_services() -> ChannelServices:
    whatsapp = WhatsAppSettings.model_validate({})
    database = PostgresDatabase(Settings.model_validate({}).database_url)
    inbox = ChannelInbox(
        database,
        _specialists(database),
        WhatsAppClient(whatsapp),
        business_id=whatsapp.business_id,
        channel=CHANNEL,
        run_timeout_seconds=_run_timeout(),
    )
    return ChannelServices(whatsapp, inbox)


def build_telegram_services() -> TelegramServices:
    telegram = TelegramSettings.model_validate({})
    database = PostgresDatabase(Settings.model_validate({}).database_url)
    inbox = ChannelInbox(
        database,
        _specialists(database),
        TelegramClient(telegram),
        business_id=telegram.business_id,
        channel=TELEGRAM_CHANNEL,
        run_timeout_seconds=_run_timeout(),
    )
    return TelegramServices(telegram, inbox)


@lru_cache(maxsize=1)
def configured_channel_services() -> ChannelServices:
    return build_channel_services()


@lru_cache(maxsize=1)
def configured_telegram_services() -> TelegramServices:
    return build_telegram_services()
