# AI Incident Investigator

Investigate a checkout outage from two signals, retrieve a relevant runbook, and save an evidence-backed hypothesis for human review. The offline demo works without cloud credentials or an LLM. Ollama can replace the deterministic summary when configured.

## Reproduce the incident

Use Python 3.12 in the project directory.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest -v
python investigate.py run
```

A simulated 18% HTTP error ratio and one deployment annotation select RB-01. The recommended first check compares errors by release. A nearby deployment is a clue, not proof of the cause.

Copy the generated incident ID into the following commands.

```bash
id=REPLACE_WITH_INCIDENT_ID
python investigate.py show "$id"
python investigate.py approve "$id"
python investigate.py show "$id"
```

Use `reject` in place of `approve` to decline the recommendation. SQLite allows a single transition from pending to approved or rejected. Approval records the decision only. There is no deployment, rollback, or other write capability against monitored services.

## Run in Docker

```bash
docker compose build
docker compose run --rm investigator run
docker compose run --rm investigator show REPLACE_WITH_INCIDENT_ID
```

Reports persist in the Compose volume. The host CLI stores its own reports in `reports.db` by default.

## Architecture

1. LangGraph starts a local MCP server over stdio. Two fixed read-only tools collect the error ratio and count deployment annotations. A failed collection gets one retry. Missing or non-finite metrics stop the run.
2. A tag lookup retrieves the most specific matching entry in `runbooks.json`. The demo uses a 5% threshold. Low aggregate errors prompt a check of individual segments.
3. A deterministic template or Ollama receives the selected runbook and evidence. The report preserves the metrics, annotation count, and runbook alongside the hypothesis.
4. The CLI commits completed reports to SQLite. Review is a separate command. Work interrupted before the report is saved must be rerun.

## Optional integrations

| Setting | Purpose |
| --- | --- |
| SIGNALS | Defaults to demo. Set to live to require both monitoring services. |
| PROMETHEUS_URL | Base URL accessible from the process. The query expects http_requests_total with job checkout and a status label. |
| GRAFANA_URL | Grafana base URL. Annotations should carry checkout and deploy tags. The window covers 30 minutes. |
| GRAFANA_TOKEN | Read-only service token supplied through the environment. |
| OLLAMA_URL | Trusted Ollama base URL such as http://localhost:11434 for a host process. Omit to use templates. |
| MODEL | Defaults to qwen2.5:3b. Pull the model before use. |

Example with local Ollama and simulated evidence, using the Python environment above.

```bash
ollama pull qwen2.5:3b
OLLAMA_URL=http://localhost:11434 python investigate.py run
```

## Limits

This is a single-user learning project. The reviewer is not authenticated. Live mode expects an accessible Prometheus endpoint and matching Grafana tags. The deployment count covers the returned annotation page. Adapt the fixed queries to your environment and validate generated text before relying on it. Keep tokens outside Git. Only send telemetry to an approved model endpoint.
