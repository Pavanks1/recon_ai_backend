from io import BytesIO
from pathlib import PurePath
from zipfile import BadZipFile

from fastapi import HTTPException
from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_DOCUMENT_BYTES = 15 * 1024 * 1024
SUPPORTED_TYPES = {".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}


def _tesseract_image(image_bytes: bytes) -> str:
    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="Image OCR requires pytesseract and Pillow. Install the project requirements.",
        ) from exc

    try:
        with Image.open(BytesIO(image_bytes)) as image:
            return pytesseract.image_to_string(image)
    except pytesseract.TesseractNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Tesseract OCR is selected but its executable is not installed or configured.",
        ) from exc
    except (OSError, pytesseract.TesseractError) as exc:
        raise HTTPException(status_code=422, detail="The uploaded image could not be read by OCR.") from exc


def _extract_pdf(data: bytes, ocr_provider: str) -> str:
    try:
        reader = PdfReader(BytesIO(data))
        page_text = [page.extract_text() or "" for page in reader.pages]
    except (PdfReadError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="The uploaded PDF is invalid or encrypted.") from exc

    if ocr_provider == "tesseract" and any(not text.strip() for text in page_text):
        try:
            import pypdfium2 as pdfium
            import pytesseract
        except ImportError as exc:
            raise HTTPException(
                status_code=503,
                detail="Scanned PDF OCR requires pypdfium2, pytesseract, and Pillow.",
            ) from exc

        try:
            with pdfium.PdfDocument(data) as document:
                for index, text in enumerate(page_text):
                    if not text.strip():
                        page = document[index]
                        bitmap = page.render(scale=2)
                        page_text[index] = pytesseract.image_to_string(bitmap.to_pil())
        except pytesseract.TesseractNotFoundError as exc:
            raise HTTPException(
                status_code=503,
                detail="Tesseract OCR is selected but its executable is not installed or configured.",
            ) from exc
        except (RuntimeError, ValueError, OSError, pytesseract.TesseractError) as exc:
            raise HTTPException(status_code=422, detail="The scanned PDF could not be processed by OCR.") from exc

    text = "\n".join(page_text).strip()
    if not text:
        raise HTTPException(
            status_code=422,
            detail="No text was found in the PDF. Select Tesseract OCR for scanned documents.",
        )
    return text


def extract_document(filename: str, data: bytes, ocr_provider: str) -> tuple[str, str]:
    extension = PurePath(filename or "").suffix.lower()
    if extension not in SUPPORTED_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported document type. Supported extensions: {', '.join(sorted(SUPPORTED_TYPES))}.",
        )
    if not data:
        raise HTTPException(status_code=422, detail="The uploaded document is empty.")
    if len(data) > MAX_DOCUMENT_BYTES:
        raise HTTPException(status_code=413, detail="Each document must be 15 MB or smaller.")

    if extension == ".pdf":
        text = _extract_pdf(data, ocr_provider)
    elif extension == ".docx":
        try:
            document = Document(BytesIO(data))
            paragraphs = [paragraph.text for paragraph in document.paragraphs]
            paragraphs.extend(
                cell.text
                for table in document.tables
                for row in table.rows
                for cell in row.cells
            )
            text = "\n".join(paragraphs).strip()
        except (BadZipFile, PackageNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=422, detail="The uploaded DOCX file is invalid.") from exc
    elif extension == ".txt":
        text = data.decode("utf-8-sig", errors="replace").strip()
    else:
        if ocr_provider == "tesseract":
            text = _tesseract_image(data).strip()
        else:
            raise HTTPException(
                status_code=422,
                detail="Image documents require Tesseract OCR. Set active_ocr to 'tesseract'.",
            )

    if not text:
        raise HTTPException(status_code=422, detail="No readable text was found in the uploaded document.")
    if len(text) > 100_000:
        text = text[:100_000]
    return text, extension.removeprefix(".")
