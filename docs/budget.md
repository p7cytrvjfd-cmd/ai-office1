# Supervised specialist inference budget

All paid calls through the specialist worker CLI now require an owner-configured budget for the task's project. The existing internal execute_one function accepts a ledger; legacy internal calls without a ledger still exist for fixtures and compatibility. Do not expose them as autonomous execution entry points. The workspace run-one CLI also reserves against the exact project job. Council, academy, workspace review, advisory audit and footage entry points have separate spending behavior. This is not a universal billing cap.

Use an existing owner-created project:

```sh
python -m ai_office.budget --db office.db configure --project PROJECT_ID --limit-usd 5 --reserve-usd 0.10
python -m ai_office.budget --db office.db status --project PROJECT_ID
```

Amounts above are illustrative, not recommended defaults or verified provider prices. There is no default funded budget. The operator chooses a conservative per-call reservation and aggregate project limit; a reservation is not a provider-side price ceiling. Provider cost may exceed it. Record the full reported charge, even when that exceeds the remaining budget. The ledger blocks a new call when available money is less than the next reservation. Enforce a separate provider-account spending cap for real hard financial protection.

One unresolved inference reservation per project. Before contacting a provider, reserve in a SQLite write transaction, bound to a running job and its actual project. Automatic Gateway retries are forbidden in the budgeted path. Missing/invalid cost or ambiguous provider failure keeps funds held and blocks subsequent calls for that project. A process crash leaves a durable reserved entry and also blocks further calls. Re-enqueue alone cannot bypass the block. Valid output with missing billing can still be submitted for review. A reported cost is rounded upward to integer USD microdollars and settled before submission; a failed artifact submission does not erase the spend.

After verifying the provider request has ended and checking billing evidence, the owner may reconcile an unresolved reservation:

```sh
python -m ai_office.budget --db office.db reconcile --attempt JOB_ID --charged-usd 0.08 --note "Confirmed charge from provider billing" --request-stopped
```

Never reconcile an active request. The flag records a trusted operator assertion, not proof of termination. Cost 0 requires evidence of no charge. A successful reconciliation does not itself recover a stuck work job; use the existing abandon/re-enqueue workflow after verifying execution has stopped. Do not automatically assume that a timeout or HTTP error was free. Providers that do not return monetary costs (including some OpenAI replies) will require manual reconciliation until a verified pricing/billing adapter is available.

This is an internal trusted CLI, not authenticated multi-tenant accounting. No cross-project budget, account balance API, model-price registry, automatic retry or blanket charge guarantee yet. No real paid calls were made in this checkpoint.
