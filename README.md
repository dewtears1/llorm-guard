# llorm-guard

Read-only service discovery and x402 preflight checks via [LLORM](https://llorm.com). Preflight does not guarantee service delivery; this example does not run, pay for, or rate any service.

## Install

```bash
python -m pip install llorm-guard==0.1.1
```

## Read-only quick start

```python
from llorm_guard import LlormClient

results = LlormClient().discover_service("weather forecast", max_price_usd=0.01)
for item in results[:3]:
    print(item.get("name") or item.get("title") or "Unnamed service", item.get("url") or item.get("endpoint") or "")
if not results:
    print("No matching services found.")
```

Report outcomes only after a real service call. Do not treat catalogue results as proof of service availability or independent demand.

## MCP

LLORM's core MCP endpoint is `https://llorm.com/hub/mcp?profile=core`.

## Release check

After building, run `bash scripts/smoke-wheel.sh dist/*.whl` before uploading. This installs the built wheel offline into a fresh temporary directory, tests imports, and checks nonempty and empty discovery using mocked HTTP. It does not check the live API.
