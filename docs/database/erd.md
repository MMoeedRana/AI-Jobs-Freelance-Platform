# Database (migration `0001_foundation`)

Conventions: UUID primary keys, `timestamptz` (UTC), string enums stored as `VARCHAR` + `CHECK`,
named constraints, case-insensitive unique email index, JSONB only for metadata. All changes through Alembic.

```mermaid
erDiagram
  users ||--o{ user_sessions : has
  users ||--o{ auth_tokens : has
  users ||--o{ user_consents : records
  users ||--o{ organization_members : joins
  organizations ||--o{ organization_members : has
  users ||--o{ audit_logs : acts
  organizations ||--o{ audit_logs : scopes
  users ||--o{ llm_calls : triggers
  knowledge_documents ||--o{ knowledge_chunks : split_into
  users ||--o{ knowledge_documents : owns
  organizations ||--o{ knowledge_documents : owns

  users { uuid id PK
    varchar email "unique lower()"
    varchar full_name
    text password_hash "argon2id"
    varchar account_type "talent|employer"
    varchar platform_role "user|support|moderator|admin"
    timestamptz email_verified_at
    bool is_active
    timestamptz deleted_at }
  user_sessions { uuid id PK
    uuid user_id FK
    varchar refresh_token_hash UK
    varchar previous_token_hash
    inet ip_address
    timestamptz expires_at
    timestamptz revoked_at }
  auth_tokens { uuid id PK
    uuid user_id FK
    varchar purpose "email_verification|password_reset"
    varchar token_hash UK
    timestamptz expires_at
    timestamptz used_at }
  user_consents { uuid id PK
    uuid user_id FK
    varchar consent_type
    bool granted
    varchar policy_version }
  organizations { uuid id PK
    varchar name
    varchar slug UK
    varchar kind "employer|client|hybrid"
    varchar verification_status }
  organization_members { uuid id PK
    uuid organization_id FK
    uuid user_id FK
    varchar role "owner|admin|recruiter|client_manager|analyst" }
  audit_logs { uuid id PK
    uuid actor_user_id FK
    uuid organization_id FK
    varchar action
    jsonb metadata
    varchar request_id }
  llm_calls { uuid id PK
    varchar provider
    varchar model
    varchar status
    int latency_ms
    int input_tokens
    int output_tokens }
  knowledge_documents { uuid id PK
    uuid owner_user_id FK
    uuid organization_id FK
    varchar source_type
    varchar title }
  knowledge_chunks { uuid id PK
    uuid document_id FK
    text content
    vector embedding "768, HNSW cosine" }
```
