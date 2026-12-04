# Invoice vs Purchase Order Reconciliation API

This folder contains the backend API for uploading an invoice and a purchase order, extracting their contents, comparing the fields, and keeping a transaction history. The repository currently has no frontend; the API is documented automatically at `/docs`.

## Run locally

Run these commands from the `recon-py` folder:

```powershell
python -m pip install -r .\requirements.txt
```

By default the API uses a local SQLite database (`reconai.db`) so it can start without additional services. To use local PostgreSQL, create a database (for example, `reconai`) and set the connection string before starting the API:

```powershell
$env:DATABASE_URL = "postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/reconai"
python -m uvicorn main:app --reload
```

Do not commit database passwords or provider API keys. The API intentionally has no authentication yet; keep it bound to localhost or add authentication before exposing it to a network.

## Document comparison

`POST /api/v1/compare` accepts multipart fields `upload_invoice` and `upload_po`; optional fields are `ruleset_id` and `user_name`. PDF, DOCX, and TXT documents are read directly. Image and scanned-PDF OCR requires the `tesseract` OCR provider, the Python packages in `requirements.txt`, and the separately installed Tesseract executable. Documents are limited to 15 MB each.

The default `rules` comparison extracts supplier, PO number, currency, subtotal, tax, and total. It reports a review (rather than a false match) if there are no comparable fields. Custom rule-set instructions require an enabled LLM provider; requests using a custom rule set with the `rules` provider return a validation error rather than silently ignoring those instructions. Comparisons are stored without retaining the original document bytes or extracted full text.

LLM providers are optional. Uploaded invoice/PO text is sent to the selected LLM provider; use `rules` or local Ollama if the documents must remain local. Set the active provider and model through `POST /api/v1/config/update`:

```json
{
  "active_ocr": "built_in",
  "active_llm": "ollama",
  "active_model": "llama3.2",
  "mismatch_threshold": 0.6
}
```

`active_llm` may be `rules`, `gemini`, `ollama`, or `openai_compatible`; `active_ocr` may be `built_in` or `tesseract`. LLM requests use temperature `0` and require valid JSON output. Gemini uses `GEMINI_API_KEY` and defaults to `gemini-2.0-flash` if `active_model` is blank; `GEMINI_MODEL` can override that default. Ollama uses `OLLAMA_BASE_URL` (defaults to `http://localhost:11434`). OpenAI-compatible providers use `OPENAI_COMPATIBLE_BASE_URL` and `OPENAI_COMPATIBLE_API_KEY`. Provider credentials are read from environment variables, not stored in the database. A provider/network/response error is returned to the caller; the API does not silently substitute a different comparison engine.

The result includes a status (`match`, `mismatch`, or `review`), confidence (0–1), match/mismatch percentages (0–100), field comparisons, and mismatches. A transaction is marked `mismatch` when its mismatch ratio exceeds the configured threshold (0–1, default `0.6`) or its confidence is below `0.4`.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/compare` | Compare uploaded invoice and PO |
| `GET` | `/api/v1/transactions?limit=10` | Recent transaction history (up to 100) |
| `GET` | `/api/v1/transactions/{transaction_id}` | Get a comparison and its JSON result |
| `GET`, `POST` | `/api/v1/rulesets` | List or create rule sets |
| `GET`, `PUT`, `DELETE` | `/api/v1/rulesets/{ruleset_id}` | Read, update, or delete a rule set |
| `GET`, `PUT` | `/api/v1/config` | Read or update OCR/LLM configuration |
| `GET` | `/api/v1/dashboard/summary?days=30` | Match, mismatch, review, and daily totals |
| `GET` | `/health` | Check API and database connectivity |

Legacy `/api/v1/ruleset/...`, `/api/v1/config/update`, and `/api/v1/dashboard/match_vs_missmatch` paths are also retained.
