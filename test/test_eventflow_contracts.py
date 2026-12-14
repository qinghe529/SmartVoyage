import unittest

from SmartVoyage.config import Config
from SmartVoyage.contracts import (
    create_confirmation_token,
    is_affirmative,
    make_idempotency_key,
    verify_confirmation_token,
)


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.config = Config()

    def test_idempotency_key_is_stable(self):
        first = make_idempotency_key("U1", "S1", "D1", 2, "create_order")
        second = make_idempotency_key("U1", "S1", "D1", 2, "create_order")
        self.assertEqual(first, second)

    def test_confirmation_token_binds_user_and_operation(self):
        token = create_confirmation_token(
            self.config.app_secret,
            "create_order",
            "USER-001",
            "draft-1",
            1,
        )
        self.assertTrue(
            verify_confirmation_token(
                token,
                self.config.app_secret,
                "create_order",
                "USER-001",
                "draft-1",
                1,
            )
        )
        self.assertFalse(
            verify_confirmation_token(
                token,
                self.config.app_secret,
                "cancel_order",
                "USER-001",
                "draft-1",
                1,
            )
        )

    def test_confirmation_words(self):
        self.assertTrue(is_affirmative("确认下单"))
        self.assertTrue(is_affirmative("确认取消"))
        self.assertFalse(is_affirmative("可能吧"))


if __name__ == "__main__":
    unittest.main()
