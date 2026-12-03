-- Runtime A2A tenant registry. The orchestrator owns this table; the A2A
-- server reads the whole enabled set over HTTP and never connects to Postgres.
CREATE TABLE IF NOT EXISTS a2a_tenants (
    tenant TEXT PRIMARY KEY,
    repo TEXT NOT NULL,
    ref TEXT NOT NULL DEFAULT 'main',
    entry_role TEXT NOT NULL,
    serving_roles TEXT[] NOT NULL,
    role_definitions JSONB NOT NULL,
    authz JSONB NOT NULL,
    external BOOLEAN NOT NULL DEFAULT FALSE,
    provider JSONB NOT NULL DEFAULT '{}'::jsonb,
    card JSONB NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT a2a_tenants_repo_format CHECK (repo ~ '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$'),
    CONSTRAINT a2a_tenants_roles_nonempty CHECK (card IS NOT NULL AND cardinality(serving_roles) > 0),
    CONSTRAINT a2a_tenants_authz_shape CHECK (
        jsonb_typeof(authz) = 'object'
        AND jsonb_typeof(authz->'providesTo') = 'array'
        AND jsonb_typeof(authz->'roles') = 'object'
    )
);

CREATE INDEX IF NOT EXISTS idx_a2a_tenants_enabled ON a2a_tenants (tenant) WHERE enabled = TRUE;

COMMENT ON TABLE a2a_tenants IS
    'Consumer self-registration records used by the stateless A2A server; contract agent-templates/contracts/a2a/v1/schema/tenant-registration.schema.json';
