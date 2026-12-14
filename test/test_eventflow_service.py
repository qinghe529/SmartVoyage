import unittest
from uuid import uuid4

from SmartVoyage.config import Config
from SmartVoyage.contracts import create_confirmation_token, make_idempotency_key
from SmartVoyage.query_data.eventflow_service import EventFlowService


class EventFlowServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = Config()
        cls.service = EventFlowService(cls.config)

    def _stock(self):
        events = self.service.search_events(keyword="周杰伦", limit=10)
        for event in events["data"]:
            for performance in event["performances"]:
                if performance["id"] != "PERF-001":
                    continue
                for ticket in performance["tickets"]:
                    if ticket["id"] == "TT-001":
                        return ticket["remaining_stock"]
        self.fail("TT-001 not found")

    def test_search_and_weather(self):
        events = self.service.search_events(city="上海")
        self.assertEqual(events["status"], "success")
        self.assertTrue(events["data"])
        weather = self.service.query_weather("上海", "2026-11-20")
        self.assertEqual(weather["status"], "success")
        self.assertEqual(weather["data"]["city"], "上海")

    def test_order_idempotency_ownership_and_cancel(self):
        before = self._stock()
        draft_id = f"test-draft-{uuid4().hex}"
        key = make_idempotency_key(
            "USER-001", "test-session", draft_id, 1, "create_order"
        )
        token = create_confirmation_token(
            self.config.app_secret,
            "create_order",
            "USER-001",
            draft_id,
            1,
        )
        args = {
            "user_id": "USER-001",
            "performance_id": "PERF-001",
            "ticket_type_id": "TT-001",
            "quantity": 1,
            "idempotency_key": key,
            "request_id": "test-request",
            "confirmation_token": token,
            "draft_id": draft_id,
            "draft_version": 1,
        }
        first = self.service.create_order(**args)
        self.assertEqual(first["status"], "success", first)
        second = self.service.create_order(**args)
        self.assertEqual(second["status"], "success", second)
        self.assertEqual(first["data"]["id"], second["data"]["id"])
        self.assertEqual(self._stock(), before - 1)

        forbidden = self.service.get_order("USER-002", first["data"]["id"])
        self.assertEqual(forbidden["status"], "no_data")

        cancel_token = create_confirmation_token(
            self.config.app_secret,
            "cancel_order",
            "USER-001",
            first["data"]["id"],
            1,
        )
        cancelled = self.service.cancel_order(
            "USER-001",
            first["data"]["id"],
            cancel_token,
            "test-cancel",
        )
        self.assertEqual(cancelled["status"], "success", cancelled)
        self.assertEqual(self._stock(), before)

        cancelled_again = self.service.cancel_order(
            "USER-001",
            first["data"]["id"],
            cancel_token,
            "test-cancel-2",
        )
        self.assertEqual(cancelled_again["status"], "success")
        self.assertEqual(self._stock(), before)


if __name__ == "__main__":
    unittest.main()
