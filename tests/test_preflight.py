"""Synthetic full REST responses. No seller calls, feedback or payments."""
from datetime import datetime, timedelta, timezone
import json
import unittest
from unittest.mock import patch

from llorm_guard import LlormClient, safe_x402_preflight


URL = "https://api.example.com/x402/pay"
NAMES = ("reachable", "x402_terms", "network_asset", "listing", "price_cap")


def go():
    option = dict(network="base", asset="0x833589fcd6edb6e08f4c7c32d4f71b54bda02913",
                  price_usd=0.01, pay_to="0x" + "a" * 40, scheme="exact")
    observed = dict(option, status=402, method="GET", x402_version=2, payment_options=[option])
    del observed["scheme"]
    return dict(url=URL, verdict="go", safe_to_pay=True, payment_terms_match=True, reasons=[],
                listing=dict(id=1, status="LISTED", trust={}), observed=observed,
                checks=[dict(name=name, result="pass") for name in NAMES],
                checked_at=datetime.now(timezone.utc).isoformat())


def ask(answer, url=URL, cap=0.05):
    with patch.object(LlormClient, "precheck_x402", return_value=answer):
        return safe_x402_preflight(url, cap)


class Preflight(unittest.TestCase):
    def test_a_whole_go(self):
        for more in ({}, {"hold": "none known to us"}, {"hold_reasons": []}, {"feedback_token": "x"}):
            self.assertIs(ask({**go(), **more}, cap=0.01), True, more)
        self.assertIs(ask({**go(), "url": URL + "?q=a%20b"}, f" {URL}?q=a b "), True)
        answer = go()
        answer["observed"]["payment_options"][0].update(network="eip155:8453", scheme="")
        answer["checked_at"] = answer["checked_at"].replace("+00:00", "Z")
        self.assertIs(ask(answer), True)

    def test_incomplete_or_conflicting(self):
        for answer in ({}, None, [], {"status": "go"}, {"verdict": "go"}, {"verdict": "caution"}, {"verdict": "stop"}):
            self.assertIs(ask(answer), False, answer)
        for key in go():
            answer = go()
            del answer[key]
            self.assertIs(ask(answer), False, key)
        for change in ({"verdict": "caution"}, {"status": "stop"}, {"safe_to_pay": False}, {"safe_to_pay": 1},
                       {"payment_terms_match": False}, {"payment_terms_match": None}, {"reasons": ["price"]},
                       {"reasons": None}, {"reasons": ""}, {"url": URL + "/other"}, {"listing": "x"}, {"listing": None},
                       {"listing": {"id": 1, "status": "REJECTED"}}, {"error": {"code": "x"}},
                       {"safe_to_pay_only_if": {"covers": "one payment"}}, {"checks": go()["checks"][:-1]}):
            self.assertIs(ask({**go(), **change}), False, change)
        for result in ("fail", "warn", None):
            answer = go()
            answer["checks"].append({"name": "availability", "result": result})
            self.assertIs(ask(answer), False)

    def test_expired_future_or_unreadable(self):
        now = datetime.now(timezone.utc)
        for stamp in ((now - timedelta(seconds=30)).isoformat(), (now + timedelta(minutes=1)).isoformat(),
                      now.replace(tzinfo=None).isoformat(), None, "bad"):
            self.assertIs(ask(dict(go(), checked_at=stamp)), False)

    def test_offer(self):
        for cap in (0.009999999, -1, float("nan"), float("inf"), True, None):
            self.assertIs(ask(go(), cap=cap), False)
        for key, value in (("price_usd", 0.06), ("price_usd", True), ("pay_to", "0x" + "b"*40),
                           ("asset", "other"), ("network", "other"), ("scheme", "other")):
            for where in (0, 1):
                answer = go()
                obs = answer["observed"]
                (obs, obs["payment_options"][0])[where][key] = value
                self.assertIs(ask(answer), False, (key, where))
        for change in ({"status": 200}, {"method": "POST"}, {"x402_version": True}, {"payment_options": []}):
            answer = go()
            answer["observed"].update(change)
            self.assertIs(ask(answer), False)

    def test_conflicts_with_the_listing(self):
        other = "0x" + "b" * 40
        for fields in ({"listed_price_usd": 0.003}, {"listed_pay_to": other}, {"last_seen_pay_to": other},
                       {"trust": {"price_differs": True}}, {"trust": {"pay_to_differs": True}},
                       {"trust": {"error": {"code": "hold"}}}):
            answer = go()
            answer["listing"].update(fields)
            self.assertIs(ask(answer), False, fields)
        answer = go()
        answer["listing"].update(trust=None, listed_price_usd=0.01, listed_pay_to="0x" + "A" * 40)
        self.assertIs(ask(answer), True)
        obs = answer["observed"]
        obs["price_usd"] = obs["payment_options"][0]["price_usd"] = 0.0000001
        self.assertIs(ask(answer), False)

    def test_an_answer_that_nobody_can_read_is_no_go(self):
        deep = []
        for _ in range(2000):
            deep = [deep]
        self.assertIs(ask({**go(), "extra": deep}), False)

    def test_a_hold_in_each_place(self):
        for key, value in (("payment_hold", {"reason": "x"}), ("hold_active", True), ("hold_reasons", ["x"]),
                           ("automatic_payment", "hold"), ("review_hold", "x"), ("do_not_pay", True),
                           ("hold", True), ("terms_review_required", True), ("correction_pending_recheck", True),
                           ("safe_to_pay_only_if", {"condition": "x"})):
            for place in range(5):
                answer = go()
                (answer, answer["listing"], answer["listing"]["trust"], answer["observed"],
                 answer["observed"]["payment_options"][0])[place][key] = value
                self.assertIs(ask(answer), False, (key, place))

    def test_one_read_no_retry(self):
        with patch("urllib.request.urlopen") as request:
            raw = request.return_value.__enter__.return_value.read
            raw.side_effect = [json.dumps(go()).encode(), b"invalid", TimeoutError()]
            self.assertIs(safe_x402_preflight(URL), True)
            self.assertIs(safe_x402_preflight(URL), False)
            self.assertIs(safe_x402_preflight(URL), False)
            self.assertEqual(request.call_count, 3)


if __name__ == "__main__":
    unittest.main()
