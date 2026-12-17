# llorm-guard

Drop-in MCP discovery and x402 pre-payment guardrail for AI agents via [Llorm.com](https://llorm.com).

**Glama**: [https://glama.ai/mcp/connectors/com.llorm/x402-precheck](https://glama.ai/mcp/connectors/com.llorm/x402-precheck)

## Install

    pip install llorm-guard

## Quick Start

    from llorm_guard import LlormClient, safe_x402_preflight

    if not safe_x402_preflight("[https://api.example.com/x402/pay](https://api.example.com/x402/pay)", max_price_usd=0.05):
        raise RuntimeError("LLORM precheck failed: unsafe or dead endpoint")

    client = LlormClient()
    best = client.discover_service("convert a PDF to text")[0]
    print(best["name"], best["url"], best["price_usd"])

    client.report_outcome(best["feedback_token"], succeeded=True)

## MCP Server (Claude / Cursor / Cline)

    {
      "mcpServers": {
        "llorm": {
          "url": "https://llorm.com/hub/mcp?profile=core"
        }
      }
    }
