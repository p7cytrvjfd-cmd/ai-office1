# AI Office 2.0
Autonomous Cognitive Organization: independent Development and Design offices, governed by a deterministic Company OS and independent audit.

## Current milestone
Phase 1: persistent task lifecycle, fixed employee identities, authorization, transactional audit events. This is a runnable control-plane foundation, not yet an LLM agent runtime.

Requires Python 3.11+. No third-party dependencies for this slice.

```sh
python -m unittest discover -s tests -v
python -m ai_office
```

The demo uses an in-memory SQLite database. Instantiate CompanyOS with a file path to persist state. Actor IDs are trusted internal service identities; an authenticated API must be added before exposing this service to users or models. No shell, network or deployment tools are enabled.

See [architecture](docs/architecture.md).
