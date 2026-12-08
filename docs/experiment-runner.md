# Experiment Runner v0.1

Owner-invoked paired acquisition for the existing scene contract protocol. Freeze a current engineering trial with 3–6 holdouts and explicitly enable research. One explicit provider/model route, 6–12 independent requests, alternating pair order, only practice text differs between the two requests for a case. No automatic retries. Resolved model string must remain constant; this does not guarantee identical provider backend, sampling parameters or determinism. No model training or causal/general competence claim. Cases and practices are sent externally; inspect them and authorize disclosure first. No raw source artifact bytes are sent.

Preflight checks capacity for all estimated reservations against project and trial budgets. Each call reserves through BudgetLedger with a running acquisition claim, current baseline and production priority. Reported cost settles before next request; missing/uncertain charge stops the run and blocks further project calls until reconciliation. Reservation estimates are not provider-side hard price caps: overspend is possible on a single call; the full reported cost is recorded. Final eligibility still checks actual total. Research runs are admitted only when production is idle, not preempted mid-request. A stopped or failed run cannot replay automatically or replace its evidence with offline input. Recovery requires confirmation that original process stopped and does not release uncertain charges.

Acquisition stores frozen requests, responses, model and usage, case and version digests and per-attempt billing references. Successful acquisition atomically submits a normal review artifact via the existing deterministic scene evaluator. Existing evaluator origin label describes offline scoring; acquisition records separately establish runtime capture, not cryptographic proof of provider identity. Approval and skill promotion recheck acquired data against report. An invalid scene is scored as a failure, not repaired or regenerated. No automatic positive verdict. Operator-supplied legacy experiments remain supported only for trials without acquisition.

```sh
python -m ai_office.experiment_runner --db office.db run --trial TRIAL_ID --cases cases.json --provider openrouter --model MODEL --allow-provider-calls
python -m ai_office.experiment_runner --db office.db status --trial TRIAL_ID
```

Six fixture-based integration tests authored. No live inference executed during development. Next: more protocols, repeated runs with a private independent evaluation dataset, model routing and explicit unified orchestration.
