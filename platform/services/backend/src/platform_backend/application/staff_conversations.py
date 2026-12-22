"""Staff start writing to a customer who has no open conversation yet."""

from typing import Any
from uuid import UUID, uuid4

from platform_backend.domain.context import PrincipalContext
from platform_backend.domain.errors import DomainFailure, ErrorCode
from platform_backend.repositories.postgres import PostgresDatabase
from platform_backend.security.policy import require_business_access, require_customer_access


def open_customer_conversation(
    database: PostgresDatabase, principal: PrincipalContext, customer_id: UUID, request_id: UUID
) -> dict[str, Any]:
    """The customer's open (or escalated) conversation, or a new one on their latest contact.

    Nothing is sent. The new conversation is the one the customer's next message joins.
    """
    with database.transaction(principal.business_id) as repository:
        require_business_access(principal, repository)
        require_customer_access(principal, repository, customer_id)
        if repository.get_customer(customer_id) is None:
            raise DomainFailure(ErrorCode.NOT_ACCESSIBLE, "Resource is not accessible")
        identity = repository.get_customer_primary_identity(customer_id)
        if identity is None:
            raise DomainFailure(
                ErrorCode.POLICY_REJECTED, "The customer has no contact to write to"
            )
        # The same lock an incoming message takes, so the two never open a chat each.
        repository.lock_sender(identity["channel"], identity["external_user_id"])
        conversation_id = repository.find_open_customer_conversation(customer_id)
        created = conversation_id is None
        if conversation_id is None:
            conversation_id = uuid4()
            repository.insert_conversation(conversation_id, customer_id, identity["id"])
            repository.append_audit(
                uuid4(),
                request_id,
                principal.actor_scope,
                "STAFF_CONVERSATION_OPENED",
                "conversation",
                conversation_id,
                {"customer_id": str(customer_id)},
            )
        row = repository.get_conversation_detail(conversation_id)
        if row is None:
            raise DomainFailure(ErrorCode.NOT_FOUND, "Conversation not found")
        return {**row, "created": created}
