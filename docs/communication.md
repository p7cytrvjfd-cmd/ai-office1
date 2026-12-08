# Employee Communication v0.1

A task-scoped consultation with existing registered CEO, specialist or auditor roles. Owner messages queue durably from Command Center. The selected role must match the task's office (auditor is project-scoped). A separate explicit CLI call runs one budgeted response. Context contains project brief, selected task status/review, bounded same-task/role history, approved relevant memory and intact active specialist practices. No access to other projects, raw artifacts or executable tools. Context may contain confidential text: preview before authorizing external disclosure. Advice does not create assignments or approve an artifact, even for the auditor role. No automated replay, agent-to-agent messaging, actual chat streaming or automatic model selection yet.

```sh
python -m ai_office.communication --db office.db preview --turn TURN_ID
python -m ai_office.communication --db office.db reply --turn TURN_ID --provider openrouter --model MODEL --allow-provider-calls
```

Project ledger charges or holds the actual attempt; missing cost fails the consultation and requires reconciliation. Running consultation has a durable claim and blocks research admission. Recovery requires stopped-process confirmation. Existing paid operator controls remain independent. Four fixture tests authored. No paid inference during development.
