"""Read-only MCP tools. Queries and endpoints are controlled by the operator."""
import os
import math
import httpx
from mcp.server.fastmcp import FastMCP

server = FastMCP("incident-signals")
QUERY = 'sum(rate(http_requests_total{job="checkout",status=~"5.."}[5m])) / sum(rate(http_requests_total{job="checkout"}[5m]))'


@server.tool()
def error_rate() -> dict:
    """Read checkout's five-minute HTTP 5xx ratio."""
    if os.getenv("SIGNALS", "demo") == "demo":
        return {"ratio": 0.18, "source": "fixture:checkout"}
    response = httpx.get(os.environ["PROMETHEUS_URL"].rstrip("/") + "/api/v1/query",
                         params={"query": QUERY}, timeout=8)
    response.raise_for_status()
    rows = response.json()["data"]["result"]
    if len(rows) != 1:
        raise ValueError("Expected one checkout error ratio")
    ratio = float(rows[0]["value"][1])
    if not math.isfinite(ratio) or not 0 <= ratio <= 1:
        raise ValueError("Unusable checkout ratio")
    return {"ratio": ratio, "source": "prometheus"}


@server.tool()
def annotations() -> dict:
    """Read recent checkout annotations, retaining only recognized deployment tags."""
    if os.getenv("SIGNALS", "demo") == "demo":
        return {"deploys": 1, "source": "fixture:grafana"}
    import time
    end = int(time.time() * 1000)
    response = httpx.get(os.environ["GRAFANA_URL"].rstrip("/") + "/api/annotations",
                         headers={"Authorization": "Bearer " + os.environ["GRAFANA_TOKEN"]},
                         params={"tags": "checkout", "from": end-1800000, "to": end}, timeout=8)
    response.raise_for_status()
    return {"deploys": sum("deploy" in row.get("tags", []) for row in response.json()),
            "source": "grafana"}


if __name__ == "__main__":
    server.run(transport="stdio")
