"""Import every model so Base.metadata is complete for Alembic autogenerate."""

from app.models.identity import (
    AccountType,
    AuthToken,
    ConsentType,
    PlatformRole,
    TokenPurpose,
    User,
    UserConsent,
    UserSession,
)
from app.models.knowledge import EMBEDDING_DIM, KnowledgeChunk, KnowledgeDocument
from app.models.organization import (
    Organization,
    OrganizationKind,
    OrganizationMember,
    OrgRole,
    VerificationStatus,
)
from app.models.platform import AuditLog, LLMCall

__all__ = [
    "EMBEDDING_DIM",
    "AccountType",
    "AuditLog",
    "AuthToken",
    "ConsentType",
    "KnowledgeChunk",
    "KnowledgeDocument",
    "LLMCall",
    "OrgRole",
    "Organization",
    "OrganizationKind",
    "OrganizationMember",
    "PlatformRole",
    "TokenPurpose",
    "User",
    "UserConsent",
    "UserSession",
    "VerificationStatus",
]
