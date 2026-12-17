# Installing Agent Trust Search (llorm-guard) — guide for AI assistants

The recommended install is the **remote** MCP server: do not clone this repository and do not start any local process. Installation is one settings entry.

## Requirements

- None. No API key, no account, no wallet, no environment variables.

## Steps (Cline)

1. Open `cline_mcp_settings.json`.
2. Add this entry inside `mcpServers`, keeping any existing servers:

```json
"agent-trust-search": {
  "type": "streamableHttp",
  "url": "https://trust.llorm.com/mcp",
  "disabled": false,
  "autoApprove": []
}
```

3. Keep `"type": "streamableHttp"`. If it is left out, Cline uses the legacy SSE transport and the connection fails.
4. Save the file. Do not add `command`, `args`, `env` or `headers`.

## Alternative: local stdio server

Use this only if the client cannot connect to remote servers. It needs Python 3.9+ and no API key.

```json
"llorm-guard": {
  "command": "uvx",
  "args": ["--from", "llorm-guard", "llorm-guard-mcp"],
  "disabled": false,
  "autoApprove": []
}
```

If `uvx` is not available, run `pip install llorm-guard` and set `"command": "llorm-guard-mcp"` with no `args`. Install only one of the two entries, not both.

## Verify

Call `search_services` with `{"query": "convert a PDF to text"}`. A list of services with a name, URL and price means the install worked.

## What to tell the user

- The tools only look up and probe services. They never hold, move or sign a payment.
- Use is free without a key: 100 searches, 20 payment prechecks and 50 deploy checks per day. Past that the server replies with an HTTP 402 price; never pay it without asking the user.
- Do not ask the user for a wallet key or any credential — none is needed.

## Troubleshooting

- Connection error or timeout: check that `type` is `streamableHttp` and the URL is exactly `https://trust.llorm.com/mcp`.
- HTTP 429 or 402: the free daily quota is used up; it resets at 00:00 UTC.
- Service status: <https://trust.llorm.com/api/trust/v1/status>
