# llorm-guard — Agent Trust Search

Check a paid API or MCP server **before your agent calls or pays it**.

Agent Trust Search ([trust.llorm.com](https://trust.llorm.com)) ranks MCP servers and x402 paid APIs by what we measure — uptime, latency and the live price — not by what they advertise. Rank cannot be bought. This repository holds a local stdio MCP server (`llorm-guard-mcp`), the install instructions for the hosted remote MCP server, and a small Python client for the same API.

**Glama**: [https://glama.ai/mcp/connectors/com.llorm/x402-precheck](https://glama.ai/mcp/connectors/com.llorm/x402-precheck)

## Safety at a glance

- **Read-only checks.** The tools look services up and probe them. They do not call the seller on your behalf.
- **Never holds or moves your money.** No tool signs, sends or forwards a payment.
- **No wallet, private key or login needed.** Nothing to paste, nothing stored on your machine.
- **Nothing to install.** The MCP server is remote (Streamable HTTP). An optional local stdio server is included for clients that need one; it only makes HTTPS calls to the same public API.
- **Free to use without a key.** Daily free quota: 100 searches, 20 payment prechecks, 50 deploy checks. Past the quota the server answers with a normal HTTP 402 price ($0.001–$0.005 per call) and your agent decides — nothing is charged automatically.

## MCP server

Endpoint: `https://trust.llorm.com/mcp` (Streamable HTTP, no auth)

### Cline

Add this to `cline_mcp_settings.json` (or use **MCP Servers → Remote Servers**, transport **Streamable HTTP**):

```json
{
  "mcpServers": {
    "agent-trust-search": {
      "type": "streamableHttp",
      "url": "https://trust.llorm.com/mcp",
      "disabled": false,
      "autoApprove": []
    }
  }
}
```

`"type": "streamableHttp"` is required — without it Cline falls back to the legacy SSE transport and the connection fails. Step-by-step notes for AI installers are in [llms-install.md](llms-install.md).

### Claude, Cursor and other clients

```json
{
  "mcpServers": {
    "agent-trust-search": {
      "url": "https://trust.llorm.com/mcp"
    }
  }
}
```

### Main tools

| Tool | What it answers |
| --- | --- |
| `search_services` | Which paid API or MCP server fits this task, ranked by measured evidence? |
| `precheck_payment` | Is this x402 URL safe to pay right now? Returns `go`, `caution` or `stop`. |
| `check_service` | Is this listed service up, how slow is it, what does it charge now? |
| `get_service` | The full stored evidence for one listed service. |
| `verify_deploy` | Is my own MCP server / x402 endpoint / REST API ready? Returns `ready`, `ready_with_warnings` or `broken`. |
| `report_outcome` | Tell the index whether a call you made succeeded. |

The full tool list, quotas and REST endpoints are in [trust.llorm.com/llms.txt](https://trust.llorm.com/llms.txt).

### Run it locally (stdio)

If your client only takes local servers, or you want to pin a version, the same tools ship as a stdio server in this package. It is standard library only and calls the public API over HTTPS.

```bash
pip install llorm-guard
llorm-guard-mcp
```

```json
{
  "mcpServers": {
    "llorm-guard": {
      "command": "uvx",
      "args": ["--from", "llorm-guard", "llorm-guard-mcp"]
    }
  }
}
```

Without `uv`, use `"command": "llorm-guard-mcp"` after `pip install llorm-guard`, or build the included `Dockerfile`. Tools: `search_services`, `precheck_payment`, `get_service`, `verify_deploy`, `report_outcome`. `LLORM_API_KEY` is optional and only raises the free quota.

### Optional: the full LLORM hub

The same search plus the wider LLORM tools is available at `https://llorm.com/hub/mcp?profile=core`. Use it instead of, not in addition to, the endpoint above.

## Python client

```bash
pip install llorm-guard
```

No dependencies (standard library only), Python 3.9+.

```python
from llorm_guard import LlormClient, safe_x402_preflight

client = LlormClient()
hits = client.discover_service("convert a PDF to text", kind="x402", max_price_usd=0.05)
if not hits or not safe_x402_preflight(hits[0]["url"], max_price_usd=0.05):
    raise RuntimeError("No candidate passed the precheck")
print(hits[0]["url"])

# Only after actual use, report the measured outcome for that same service.
# client.report_outcome(hits[0]["feedback_token"], succeeded=actual_success)
```

In 0.2.1, `safe_x402_preflight` requires an unconditional `go` for the requested URL
less than 30 seconds old, a listed service, passing checks, matching payment terms
and an observed Base USDC offer within your limit. A hold, an incomplete response,
a network error or a conditional verdict returns `False`. Use
`LlormClient.precheck_x402` to inspect the full response and any conditions.

This helper does not authorize payment or verify delivery. Compare the actual
402 offer with the observed terms before signing. Compare the debit with the
approved amount, recipient, asset and network afterwards. Do not retry while
a previous payment remains uncertain.

## Links

- Website: <https://trust.llorm.com>
- How ranking works: <https://trust.llorm.com/api/trust/v1/ranking>
- Official MCP Registry: `com.llorm/ai-trust`, `com.llorm/hub`
- PyPI: <https://pypi.org/project/llorm-guard/>
- Contact: contact@llorm.com

## License

[MIT](LICENSE)
