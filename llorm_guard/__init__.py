from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional


class LlormClient:
    BASE_URL = "https://trust.llorm.com/api/trust/v1"
    USER_AGENT = "llorm-guard/0.2.0"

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


def safe_x402_preflight(
    target_url: str, max_price_usd: float = 0.05, api_key: Optional[str] = None
) -> bool:
    client = LlormClient(api_key=api_key)
    check = client.precheck_x402(target_url, max_price_usd=max_price_usd)
    verdict = str(check.get("verdict", check.get("status", ""))).lower()
    return verdict == "go"
