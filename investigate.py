"""Collect evidence, retrieve a runbook and persist a recommendation for review."""
import argparse
import asyncio
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import TypedDict
from uuid import uuid4

import httpx
from langgraph.graph import StateGraph, START, END
from langgraph.types import RetryPolicy
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent


class State(TypedDict, total=False):
    incident: str
    metrics: dict
    events: dict
    runbook: dict
    hypothesis: str
    status: str


async def collect(state: State):
    env = {key: os.environ[key] for key in
           ("SIGNALS", "PROMETHEUS_URL", "GRAFANA_URL", "GRAFANA_TOKEN") if key in os.environ}
    params = StdioServerParameters(command=sys.executable,
                                   args=[str(ROOT / "signals_server.py")], env=env)
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        evidence = {}
        for field, name in [("metrics", "error_rate"), ("events", "annotations")]:
            result = await session.call_tool(name, {})
            if result.isError:
                raise RuntimeError(f"Unable to collect {name}")
            evidence[field] = json.loads(result.content[0].text)
        return evidence


def retrieve(state: State):
    books = json.loads((ROOT / "runbooks.json").read_text())
    tags = {"stable"}
    if state["metrics"]["ratio"] >= 0.05:
        tags = {"errors"}
        if state["events"]["deploys"]:
            tags.add("deploy")
    matches = [book for book in books if set(book["tags"]) <= tags]
    return {"runbook": max(matches, key=lambda book: len(book["tags"]))}


def analyze(state: State):
    book = state["runbook"]
    note = {"RB-01": "A deployment regression is possible. Timing alone does not prove causation.",
            "RB-02": "Upstream failures are a hypothesis. No deployment annotation was observed.",
            "RB-03": "The aggregate signal is below the demo threshold."}[book["id"]]
    if url := os.getenv("OLLAMA_URL"):
        evidence = {key: state[key] for key in ("metrics", "events", "runbook")}
        result = httpx.post(url.rstrip("/") + "/api/generate", timeout=120,
                            json={"model": os.getenv("MODEL", "qwen2.5:3b"), "stream": False,
                                  "prompt": "Give one unconfirmed hypothesis and one verification step. "
                                  "Do not invent evidence. Use this runbook and telemetry: " + json.dumps(evidence)})
        result.raise_for_status()
        note = result.json()["response"]
    return {"hypothesis": note, "status": "pending"}


def workflow():
    graph = StateGraph(State)
    graph.add_node("collect", collect, retry_policy=RetryPolicy(max_attempts=2, retry_on=Exception))
    graph.add_node("retrieve", retrieve)
    graph.add_node("analyze", analyze)
    graph.add_edge(START, "collect")
    graph.add_edge("collect", "retrieve")
    graph.add_edge("retrieve", "analyze")
    graph.add_edge("analyze", END)
    return graph.compile()


def store(db, report):
    db.execute("CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, body TEXT, status TEXT)")
    body = {k: v for k, v in report.items() if k != "status"}
    db.execute("INSERT INTO reports VALUES (?,?,?)",
               (report["incident"], json.dumps(body), "pending"))


def read(db, key, decision=None):
    if decision:
        if decision not in ("approved", "rejected"):
            raise ValueError("Invalid decision")
        cursor = db.execute("UPDATE reports SET status=? WHERE id=? AND status='pending'",
                            (decision, key))
        if cursor.rowcount != 1:
            raise ValueError("Unknown or already reviewed report")
    row = db.execute("SELECT body,status FROM reports WHERE id=?", (key,)).fetchone()
    if not row:
        raise ValueError("Unknown report")
    return {**json.loads(row[0]), "status": row[1]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["run", "show", "approve", "reject"])
    parser.add_argument("id", nargs="?")
    args = parser.parse_args()
    if args.action != "run" and not args.id:
        parser.error("Provide the incident ID")
    if os.getenv("SIGNALS", "demo") not in ("demo", "live"):
        parser.error("SIGNALS must be demo or live")
    with sqlite3.connect(os.getenv("REPORT_DB", "reports.db")) as conn:
        if args.action == "run":
            output = asyncio.run(workflow().ainvoke({"incident": str(uuid4())}))
            store(conn, output)
        else:
            output = read(conn, args.id, {"approve": "approved", "reject": "rejected"}.get(args.action))
        print(json.dumps(output, indent=2))
