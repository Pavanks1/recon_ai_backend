import asyncio
import unittest
from io import BytesIO
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from starlette.datastructures import UploadFile

from database.db_connection import AppConfig, Base, RuleSet, Transaction
from endpoints.transaction_routes import DEFAULT_RULES, _compare_documents


class CompareRouteTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine)()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    @staticmethod
    def _uploads():
        invoice = UploadFile(
            BytesIO(b"Supplier: Acme\nPO Number: PO-100\nCurrency: USD\nTotal: 1200"),
            filename="invoice.txt",
        )
        purchase_order = UploadFile(
            BytesIO(b"Supplier: ACME\nPO Number: PO-100\nCurrency: USD\nTotal: 1200.00"),
            filename="purchase-order.txt",
        )
        return invoice, purchase_order

    def test_comparison_is_persisted_with_structured_result(self):
        invoice, purchase_order = self._uploads()
        result = asyncio.run(
            _compare_documents(invoice, purchase_order, None, "tester", self.db)
        )

        saved = self.db.get(Transaction, result["transaction_id"])
        self.assertEqual(result["status"], "match")
        self.assertEqual(result["match_percentage"], 100)
        self.assertIsNotNone(saved)
        self.assertEqual(saved.result_json["comparisons"], result["comparisons"])

    def test_custom_rules_are_not_silently_ignored_by_rules_provider(self):
        ruleset = RuleSet(
            ruleset_id=str(uuid4()),
            ruleset_name="Custom",
            rules="Compare delivery dates.",
            default_rules=DEFAULT_RULES,
        )
        self.db.add(ruleset)
        self.db.add(AppConfig(id=1, active_llm="rules", active_ocr="built_in"))
        self.db.commit()
        invoice, purchase_order = self._uploads()

        with self.assertRaises(HTTPException) as raised:
            asyncio.run(
                _compare_documents(
                    invoice,
                    purchase_order,
                    ruleset.ruleset_id,
                    None,
                    self.db,
                )
            )

        self.assertEqual(raised.exception.status_code, 422)
        self.db.rollback()
        self.assertEqual(len(self.db.scalars(select(Transaction)).all()), 0)

    def test_gemini_config_uses_llm_comparison(self):
        self.db.add(AppConfig(id=1, active_llm="gemini", active_ocr="tesseract"))
        self.db.commit()
        invoice, purchase_order = self._uploads()
        llm_result = {
            "status": "match",
            "confidence": 0.9,
            "summary": "Values match.",
            "match_percentage": 100,
            "mismatch_percentage": 0,
            "comparisons": [],
            "mismatches": [],
        }

        with patch(
            "endpoints.transaction_routes.compare_with_llm",
            new=AsyncMock(return_value=llm_result),
        ) as compare_with_llm:
            result = asyncio.run(
                _compare_documents(invoice, purchase_order, None, "tester", self.db)
            )

        self.assertEqual(result["status"], "match")
        self.assertEqual(compare_with_llm.await_args.args[2], "gemini")
        self.assertEqual(compare_with_llm.await_args.args[3], "")


if __name__ == "__main__":
    unittest.main()
