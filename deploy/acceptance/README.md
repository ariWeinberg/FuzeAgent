# A2A acceptance workflow setup

The manual/reusable Phase-3 workflow builds the A2A image, installs `a2a-shared`
from `deploy/helm/a2a-shared` into a disposable kind cluster, and runs the complete
live test tier. The chart syncs the current FuzePlan repository projection, so the
callee's checked-in `providesTo` policy is exercised directly. The workflow also calls
the deployed FuzePlan endpoint for the cross-product test that creates Jira tickets.
Per-PR CI remains the independent conformance tier.

Configure these repository or environment secrets before dispatching the workflow
or calling it from a rollout workflow:

| Secret | Purpose |
| --- | --- |
| `A2A_ACCEPTANCE_ISSUER_URL` | Reachable OIDC issuer whose JWKS endpoint validates both test tokens from the runner and the kind pod. |
| `A2A_ACCEPTANCE_AUDIENCE` | Audience expected by the shared server and included in both test tokens. |
| `A2A_TEST_OIDC_TOKEN` | Short-lived test token for a subject on FuzePlan's `providesTo` allowlist (currently `FuzeSales`). |
| `A2A_TEST_UNAUTH_TOKEN` | Short-lived test token for a subject absent from that allowlist. |
| `A2A_FUZEPLAN_BASE_URL` | Reachable deployed FuzePlan A2A endpoint with Jira integration enabled; the cross-product test verifies returned Jira ticket artifacts. |

Tokens must be valid when the workflow runs, use the configured issuer/audience,
and represent the stated caller subjects. The FuzePlan endpoint must accept the
allowlisted token and have working Jira credentials. The disposable chart deployment
uses the echo provider for protocol, authorization, and state-machine checks; it does
not stand in for the Jira-producing cross-product check. The FuzePlan repository's
`providesTo` backfill must be merged before the gate can pass its allowlisted-caller
checks.

For `workflow_call`, pass all five secrets explicitly or use `secrets: inherit` from
the caller. A missing secret, unreachable endpoint, denied allowlisted token, failed
Jira operation, or missing ticket artifacts fails the gate; no live check is
deselected or treated as optional.
