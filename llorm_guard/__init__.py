from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from http.client import HTTPException
import json
import math
import re
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional


class LlormClient:
    BASE_URL = "https://trust.llorm.com/api/trust/v1"
    USER_AGENT = "llorm-guard/0.2.1"

    def __init__(self, api_key: Optional[str] = None, timeout: float = 10.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    def _request(
        self,
        path: str,
        method: str = "GET",
        params: Optional[Dict[str, Any]] = None,
        body: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        url = f"{self.BASE_URL}{path}"
        if params:
            clean_params = {k: v for k, v in params.items() if v is not None}
            if clean_params:
                url = f"{url}?{urllib.parse.urlencode(clean_params)}"

        headers = {
            "Accept": "application/json",
            "User-Agent": self.USER_AGENT,
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def discover_service(
        self,
        task_query: str,
        kind: Optional[str] = None,
        auth: Optional[str] = None,
        max_price_usd: Optional[float] = None,
        detail: str = "brief",
    ) -> List[Dict[str, Any]]:
        res = self._request(
            "/search",
            params={
                "q": task_query,
                "kind": kind,
                "auth": auth,
                "max_price_usd": max_price_usd,
                "detail": detail,
            },
        )
        return res.get("results", [])

    def precheck_x402(
        self, target_url: str, max_price_usd: Optional[float] = None
    ) -> Dict[str, Any]:
        return self._request(
            "/precheck",
            params={"url": target_url, "max_price_usd": max_price_usd},
        )

    def verify_deploy(self, server_url: str) -> Dict[str, Any]:
        return self._request("/verify", params={"url": server_url})

    def get_service(self, service_id: int) -> Dict[str, Any]:
        return self._request(f"/services/{int(service_id)}")

    def report_outcome(
        self, feedback_token: str, succeeded: bool, note: str = ""
    ) -> Dict[str, Any]:
        return self._request(
            "/feedback",
            method="POST",
            body={
                "feedback_token": feedback_token,
                "outcome": "success" if succeeded else "fail",
                "note": note,
            },
        )


# The signs of a hold that an answer can carry, at any depth. Any value but absent, None, False or empty holds.
_HOLDS = ("do_not_pay", "payment_hold", "hold_active", "review_hold", "hold_reasons",
          "terms_review_required", "correction_pending_recheck", "safe_to_pay_only_if")
_NO_HOLD = "none known to us"


def _held(value: Any) -> bool:
    if isinstance(value, list):
        return any(map(_held, value))
    if not isinstance(value, dict):
        return False
    return (any(value.get(k) for k in _HOLDS)
            or value.get("automatic_payment") not in (None, "")
            or value.get("hold") not in (None, False, "", _NO_HOLD)
            or any(map(_held, value.values())))


_REQUIRED = {"reachable", "x402_terms", "network_asset", "listing", "price_cap"}
_BASE = {"base", "eip155:8453"}
_USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"


def _price(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _matches_offer(observed: dict, listing: dict, cap: float) -> bool:
    """Bind the amount and recipient to the option assessed by the full precheck."""
    price, recipient = observed["price_usd"], observed["pay_to"]
    if (observed["status"] != 402 or observed["method"] != "GET"
            or type(observed["x402_version"]) is not int or observed["x402_version"] not in (1, 2)
            or not _price(price) or not 0 < price <= cap
            or Decimal(str(price)).as_tuple().exponent < -6
            or not re.fullmatch(r"0x[0-9a-fA-F]{40}", recipient) or int(recipient, 16) == 0
            or observed["network"].lower() not in _BASE or observed["asset"].lower() != _USDC
            or observed.get("scheme", "") not in ("", "exact")):
        return False
    # An aggregate go cannot override conflicting catalog evidence.
    if "listed_price_usd" in listing:
        stated = listing["listed_price_usd"]
        if not _price(stated) or stated != price:
            return False
    for key in ("listed_pay_to", "last_seen_pay_to"):
        if key in listing and listing[key] is not None and listing[key].lower() != recipient.lower():
            return False
    trust = listing.get("trust")
    if trust is not None and (not isinstance(trust, dict) or trust.get("error") is not None
                              or trust.get("price_differs") or trust.get("pay_to_differs")):
        return False
    options = observed["payment_options"]
    if observed.get("error") is not None or not isinstance(options, list):
        return False
    # The precheck API treats an empty scheme as exact.
    found = False
    for option in options:
        if option["network"].lower() not in _BASE or option["asset"].lower() != _USDC:
            continue  # the server can also show other currencies and networks
        if (option["scheme"] not in ("", "exact") or not _price(option["price_usd"])
                or option["price_usd"] != price or option["pay_to"].lower() != recipient.lower()):
            return False
        found = True
    return found


def _complete_go(check: dict, url: str, cap: float) -> bool:
    if (not isinstance(check, dict) or check.get("verdict") != "go" or check.get("status", "go") != "go"
            or check["safe_to_pay"] is not True or check["payment_terms_match"] is not True
            or check["url"] != url or check["reasons"] != [] or check.get("error") is not None
            or _held(check)):
        return False
    listing = check["listing"]
    if (listing["status"] != "LISTED" or type(listing["id"]) is not int or listing["id"] <= 0
            or listing.get("error") is not None):
        return False
    checks = check["checks"]
    if (not isinstance(checks, list) or any(c["result"] != "pass" for c in checks)
            or not _REQUIRED.issubset(c["name"] for c in checks)):
        return False
    stamp = check["checked_at"]
    if stamp.endswith("Z"):  # datetime.fromisoformat on Python 3.9 and 3.10
        stamp = stamp[:-1] + "+00:00"
    age = datetime.now(timezone.utc) - datetime.fromisoformat(stamp)
    return 0 <= age.total_seconds() < 30 and _matches_offer(check["observed"], listing, cap)


def safe_x402_preflight(
    target_url: str, max_price_usd: float = 0.05, api_key: Optional[str] = None
) -> bool:
    """Check one unconditional, current go. This does not authorize a payment.

    Use LlormClient.precheck_x402 for the detailed terms and any conditions.
    Compare the live 402 offer before signing and the actual debit afterwards.
    """
    try:
        if not isinstance(target_url, str) or not _price(max_price_usd):
            return False
        url = target_url.strip().replace(" ", "%20")
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or not parts.hostname or parts.username is not None or "#" in url:
            return False
        check = LlormClient(api_key=api_key).precheck_x402(target_url, max_price_usd=max_price_usd)
        return _complete_go(check, url, max_price_usd)
    except (OSError, HTTPException, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        # No automatic retry. The detailed client retains its original exceptions.
        return False
