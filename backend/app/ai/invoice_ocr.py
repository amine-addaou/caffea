"""Gemini provider adapter for read-only supplier invoice extraction."""

from __future__ import annotations

import base64
from importlib.resources import files
from urllib.parse import quote

import httpx
from pydantic import SecretStr

from app.ai.provider_usage import ProviderCall
from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.phase5 import SupplierInvoiceExtractedFields

INVOICE_PROMPT_VERSION = "invoice-v1.0"
_ITEM_PROPERTIES = {
    "name": {"type": ["string", "null"], "maxLength": 160},
    "quantity": {"type": ["number", "null"], "minimum": 0},
    "unit": {"type": ["string", "null"], "maxLength": 24},
    "unit_price": {"type": ["number", "null"], "minimum": 0},
}
_INVOICE_PROPERTIES = {
    "is_supplier_invoice": {"type": "boolean"},
    "supplier_name": {"type": ["string", "null"], "maxLength": 180},
    "invoice_number": {"type": ["string", "null"], "maxLength": 64},
    "date": {"type": ["string", "null"], "format": "date"},
    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
    "items": {
        "type": "array",
        "maxItems": 60,
        "items": {
            "type": "object",
            "properties": _ITEM_PROPERTIES,
            "required": list(_ITEM_PROPERTIES),
            "additionalProperties": False,
        },
    },
}


class InvoiceCandidate(SupplierInvoiceExtractedFields):
    is_supplier_invoice: bool


async def extract_using_gemini(
    data: bytes, mime_type: str, *, api_key: SecretStr, settings: Settings,
    provider_calls: list[ProviderCall],
) -> InvoiceCandidate:
    model = settings.gemini_model.removeprefix("models/")
    prompt = files("app.ai.prompts").joinpath(f"{INVOICE_PROMPT_VERSION}.txt").read_text("utf-8")
    try:
        async with httpx.AsyncClient(timeout=settings.ai_request_timeout_seconds) as client:
            call = ProviderCall("gemini", model)
            provider_calls.append(call)
            response = await client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{quote(model, safe='')}:generateContent",
                headers={"x-goog-api-key": api_key.get_secret_value()},
                json={
                    "systemInstruction": {"parts": [{"text": prompt}]},
                    "contents": [
                        {
                            "role": "user",
                            "parts": [
                                {
                                    "inlineData": {
                                        "mimeType": mime_type,
                                        "data": base64.b64encode(data).decode("ascii"),
                                    }
                                }
                            ],
                        }
                    ],
                    "generationConfig": {
                        "candidateCount": 1,
                        "maxOutputTokens": 8192,
                        "responseMimeType": "application/json",
                        "responseJsonSchema": {
                            "type": "object",
                            "properties": _INVOICE_PROPERTIES,
                            "required": list(_INVOICE_PROPERTIES),
                            "additionalProperties": False,
                        },
                    },
                },
            )
            response.raise_for_status()
        payload = response.json()
        call.observe(payload.get("usageMetadata"))
        candidate = payload["candidates"][0]
        if candidate.get("finishReason") != "STOP":
            raise ValueError("Gemini did not finish invoice extraction")
        call.finished = True
        text = "".join(
            part["text"]
            for part in candidate["content"]["parts"]
            if "text" in part and not part.get("thought")
        )
        return InvoiceCandidate.model_validate_json(text)
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        raise AppError(
            code="invoice_ocr_failed",
            title="Invoice Extraction Failed",
            detail="Try a clearer invoice or enter it manually. The extraction could not be read.",
            status_code=502,
        ) from exc
