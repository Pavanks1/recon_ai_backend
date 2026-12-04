import unittest
from unittest.mock import patch

from fastapi import HTTPException

from services.document_service import extract_document


class ExtractDocumentTests(unittest.TestCase):
    def test_extracts_text_file_with_tesseract_configured(self):
        text, document_type = extract_document("invoice.txt", b"Total: 10", "tesseract")

        self.assertEqual(text, "Total: 10")
        self.assertEqual(document_type, "txt")

    def test_image_with_non_tesseract_ocr_returns_a_clear_error(self):
        with patch("services.document_service._tesseract_image") as tesseract:
            with self.assertRaises(HTTPException) as raised:
                extract_document("invoice.png", b"image bytes", "LLM")

        self.assertEqual(raised.exception.status_code, 422)
        tesseract.assert_not_called()


if __name__ == "__main__":
    unittest.main()
