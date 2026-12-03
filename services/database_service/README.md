# Database utilities

FuzeAgent does not run or provision PostgreSQL. FuzeInfra owns the shared
PostgreSQL service and provisions a dedicated database and role for this app.
Runtime services receive the connection string as `DATABASE_URL` from the
FuzeInfra credential handoff.

This directory contains one-shot migration, sample-data, and connection-check
utilities only. Set `DATABASE_URL` from the approved FuzeInfra handoff before
running them. Treat it as a secret and do not print or commit it. These tools
can modify data; use the intended environment and review the command first.

The ephemeral PostgreSQL containers in CI are isolated test dependencies. They
are not a production or local-development database service.
