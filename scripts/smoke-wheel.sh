#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 1 || ! -f "$1" || "$1" != *.whl ]]; then
  echo 'Usage: bash scripts/smoke-wheel.sh path/to/package.whl' >&2
  exit 2
fi
wheel="$1"
stage="$(mktemp -d)"
trap 'rm -rf -- "$stage"' EXIT
python -m pip --isolated install --no-index --no-deps --no-cache-dir --no-compile --target "$stage" "$wheel"
python -I - "$stage" <<'PY'
import compileall
from importlib.metadata import version
import json
from pathlib import Path
import socket
import sys
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

def deny_network(*args, **kwargs):
    raise AssertionError("Unexpected network access")

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
assert compileall.compile_dir(str(root / "llorm_guard"), quiet=1)
with patch.object(socket, "socket", deny_network):
    import llorm_guard
    from llorm_guard import LlormClient, safe_x402_preflight
    assert root in Path(llorm_guard.__file__).resolve().parents
    assert callable(safe_x402_preflight)
    assert LlormClient.USER_AGENT == "llorm-guard/" + version("llorm-guard")

    with patch("urllib.request.urlopen") as urlopen:
        read = urlopen.return_value.__enter__.return_value.read
        row = {"name": "Example", "url": "https://example.com"}
        read.side_effect = [json.dumps({"results": [row]}).encode(), b'{"results":[]}']
        client = LlormClient()
        assert client.discover_service("weather forecast", max_price_usd=0.01) == [row]
        req = urlopen.call_args.args[0]
        parts = urlsplit(req.full_url)
        assert (parts.scheme, parts.netloc, parts.path) == ("https", "trust.llorm.com", "/api/trust/v1/search")
        assert parse_qs(parts.query) == {"q": ["weather forecast"], "max_price_usd": ["0.01"], "detail": ["brief"]}
        assert req.get_method() == "GET" and req.get_header("Authorization") is None
        assert client.discover_service("no match") == []
    from llorm_guard.server import SERVER_VERSION, handle
    init = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
    assert init["result"]["serverInfo"]["version"] == SERVER_VERSION == version("llorm-guard")
    assert handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    names = [t["name"] for t in handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]]
    assert names == ["search_services", "precheck_payment", "get_service", "verify_deploy", "report_outcome"]
    bad = handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "search_services", "arguments": {}}})
    assert bad["result"]["isError"] is True
    print(f"Installed llorm-guard {version('llorm-guard')}: offline import, discovery, empty results and MCP server passed.")
PY

# Test the installed artifact, independently of the source package in the working tree.
python -I - "$stage" "$(dirname "$0")/../tests" <<'PY'
from pathlib import Path
import sys
import unittest

sys.path.insert(0, sys.argv[1])
import llorm_guard
assert Path(sys.argv[1]).resolve() in Path(llorm_guard.__file__).resolve().parents
suite = unittest.defaultTestLoader.discover(sys.argv[2], pattern="test_preflight.py")
assert suite.countTestCases() > 0
if not unittest.TextTestRunner().run(suite).wasSuccessful():
    sys.exit(1)
PY
