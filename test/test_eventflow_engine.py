import unittest

from SmartVoyage.contracts import result
from SmartVoyage.eventflow_engine import EventFlowEngine


EVENT = {
    "id": "EVT-001",
    "name": "周杰伦嘉年华巡演",
    "city": "上海",
    "venue": "上海体育场",
    "performances": [
        {
            "id": "PERF-001",
            "start_time": "2026-11-20 19:30:00",
            "tickets": [
                {
                    "id": "TT-001",
                    "name": "看台",
                    "price": 680.0,
                    "remaining_stock": 10,
                }
            ],
        }
    ],
}


class FakeClient:
    def call(self, agent_name, action, *args, **kwargs):
        if action == "search_events":
            return result("success", data=[EVENT])
        if action == "create_order":
            return result(
                "success",
                data={
                    "id": "EF202611080001",
                    "event_name": "周杰伦嘉年华巡演",
                    "ticket_type_name": "看台",
                    "quantity": 2,
                    "total_amount": 1360.0,
                    "status": "CREATED",
                },
            )
        return result("no_data", message="not found")


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = EventFlowEngine(client=FakeClient(), use_llm=False)
        self.state = self.engine.new_state("USER-001")

    def test_event_query_then_prepare_and_confirm_order(self):
        found = self.engine.handle("上海有什么演唱会？", self.state)
        self.assertIn("周杰伦", found.content)
        self.state = found.state

        event = self.state["last_events"][0]
        performance = event["performances"][0]
        ticket = performance["tickets"][0]
        prepared = self.engine.prepare_order(
            self.state, event, performance, ticket, 2
        )
        self.state = prepared.state
        self.assertEqual(self.state["pending_action"]["type"], "create_order")
        self.assertIn("确认下单", prepared.content)

        confirmed = self.engine.handle("确认下单", self.state)
        self.state = confirmed.state
        self.assertEqual(self.state["last_order_id"], "EF202611080001")
        self.assertIsNone(self.state["pending_action"])


if __name__ == "__main__":
    unittest.main()
