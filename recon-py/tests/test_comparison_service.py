import asyncio
import json
import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from services.comparison_service import (
    DEFAULT_RULES,
    _llm_content,
    _parse_llm_result,
    compare_with_llm,
    compare_with_rules,
    extract_fields,
)


class CompareWithRulesTests(unittest.TestCase):
    def test_extracts_and_normalizes_matching_values(self):
        invoice = "Supplier: Acme Inc.\nPO Number: PO-100\nCurrency: USD\nTotal: $1,200.00"
        purchase_order = "Supplier: ACME, Inc\nPO Number: PO-100\nCurrency: usd\nTotal: 1200"

        result = compare_with_rules(invoice, purchase_order, 0.6)

        self.assertEqual(result["status"], "match")
        self.assertEqual(result["mismatch_percentage"], 0)
        self.assertEqual(len(result["comparisons"]), 4)

    def test_marks_comparison_mismatch_above_threshold(self):
        invoice = "Supplier: Acme\nPO Number: PO-100\nCurrency: USD\nTotal: 1200"
        purchase_order = "Supplier: Other\nPO Number: PO-200\nCurrency: EUR\nTotal: 1200"

        result = compare_with_rules(invoice, purchase_order, 0.6)

        self.assertEqual(result["status"], "mismatch")
        self.assertEqual(result["mismatch_percentage"], 75)
        self.assertEqual(len(result["mismatches"]), 3)
        self.assertEqual(result["match_percentage"], 25)

    def test_returns_review_when_no_comparable_fields_are_found(self):
        result = compare_with_rules("Invoice text", "Order text", 0.6)

        self.assertEqual(result["status"], "review")
        self.assertEqual(result["confidence"], 0)
        self.assertEqual(result["comparisons"], [])

    def test_does_not_compare_invoice_number_as_a_po_field(self):
        fields = extract_fields("Invoice Number: INV-42\nTotal: 20.00")

        self.assertNotIn("po_number", fields)

    def test_llm_results_use_the_same_percentage_contract(self):
        response = {
            "confidence": 0.9,
            "summary": "The totals differ.",
            "comparisons": [
                {"field": "Total", "invoice_value": "10", "po_value": "12", "match": False}
            ],
        }

        result = _parse_llm_result(json.dumps(response), 0.6)

        self.assertEqual(result["status"], "mismatch")
        self.assertEqual(result["match_percentage"], 0)
        self.assertEqual(result["mismatch_percentage"], 100)

    def test_rejects_non_boolean_llm_match_values(self):
        response = {
            "confidence": 0.9,
            "summary": "Result",
            "comparisons": [{"field": "Total", "match": "false"}],
        }

        with self.assertRaises(HTTPException):
            _parse_llm_result(json.dumps(response), 0.6)

    def test_reads_gemini_candidate_text(self):
        response = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {"text": '{"confidence":0.9,'},
                            {"text": "\"summary\":\"ok\",\"comparisons\":[]}"},
                        ]
                    }
                }
            ]
        }

        self.assertEqual(
            _llm_content(response, "gemini"),
            '{"confidence":0.9,"summary":"ok","comparisons":[]}',
        )

    def test_calls_native_gemini_api_with_default_model_and_json_output(self):
        result_json = {
            "confidence": 0.9,
            "summary": "Values match.",
            "comparisons": [
                {
                    "field": "Total",
                    "invoice_value": "10",
                    "po_value": "10",
                    "match": True,
                    "reason": "Values match.",
                }
            ],
        }
        response = {
            "candidates": [
                {"content": {"parts": [{"text": json.dumps(result_json)}]}}
            ]
        }

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=False):
            with patch("services.comparison_service._post_json", return_value=response) as post_json:
                result = asyncio.run(
                    compare_with_llm("Invoice Total: 10", "PO Total: 10", "gemini", "", DEFAULT_RULES, 0.6)
                )

        self.assertEqual(result["status"], "match")
        self.assertEqual(
            post_json.call_args.args[0],
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent",
        )
        self.assertEqual(post_json.call_args.args[2:], ("test-key", "x-goog-api-key"))
        self.assertEqual(
            post_json.call_args.args[1]["generationConfig"],
            {"temperature": 0, "responseMimeType": "application/json"},
        )


if __name__ == "__main__":
    unittest.main()
