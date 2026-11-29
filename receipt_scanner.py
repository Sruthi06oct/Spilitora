"""Local receipt image validation and OCR extraction."""

import os
import re
import shutil
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError


_IMAGE_MIME_TYPES = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}
_AMOUNT_PATTERN = re.compile(
    r"(?:₹|INR|Rs\.?)?\s*((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)",
    re.IGNORECASE,
)
_TOTAL_LABEL_PATTERN = re.compile(
    r"\b(?:grand\s*total|total(?:\s*(?:due|amount))?|amount\s*(?:due|payable)|"
    r"net\s*payable|balance\s*due)\b",
    re.IGNORECASE,
)
_PREFERRED_TOTAL_LABEL_PATTERN = re.compile(
    r"\b(?:grand\s*total|total\s*(?:due|amount)|amount\s*(?:due|payable)|"
    r"net\s*payable|balance\s*due)\b",
    re.IGNORECASE,
)
_GENERIC_TOTAL_LABEL_PATTERN = re.compile(r"\btotal\b", re.IGNORECASE)


def validate_receipt_image(image_data: bytes) -> str:
    if not image_data:
        raise ValueError("Choose a receipt image first.")

    try:
        with Image.open(BytesIO(image_data)) as image:
            mime_type = _IMAGE_MIME_TYPES.get(image.format or "")
            if not mime_type:
                raise ValueError("Use a JPEG, PNG, or WebP receipt image.")
            if image.width * image.height > 40_000_000:
                raise ValueError("Receipt image dimensions are too large.")
            image.verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("The uploaded file is not a valid receipt image.") from exc

    return mime_type


def scan_receipt_image(image_data: bytes) -> dict[str, str | None]:
    validate_receipt_image(image_data)
    with Image.open(BytesIO(image_data)) as image:
        prepared_image = ImageOps.exif_transpose(image).convert("L")

    tesseract_path = _find_tesseract()
    pytesseract.pytesseract.tesseract_cmd = tesseract_path
    try:
        text = pytesseract.image_to_string(prepared_image, config="--psm 6")
    except pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError("The local OCR engine was not found. Install Tesseract or set TESSERACT_CMD.") from exc
    except pytesseract.TesseractError as exc:
        raise RuntimeError(f"Receipt scanning failed: {exc}") from exc

    if not text.strip():
        raise ValueError("No readable text was found. Try a clearer receipt image.")

    return extract_receipt_fields(text)


def extract_receipt_fields(text: str) -> dict[str, str | None]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    title = next(
        (
            line[:120]
            for line in lines
            if re.search(r"[A-Za-z]", line) and not _TOTAL_LABEL_PATTERN.search(line)
        ),
        None,
    )
    suggested_amount = _find_total(lines)

    return {
        "text": "\n".join(lines)[:10000],
        "suggested_title": title,
        "suggested_amount": suggested_amount,
    }


def _find_total(lines: list[str]) -> str | None:
    for label_pattern in (_PREFERRED_TOTAL_LABEL_PATTERN, _GENERIC_TOTAL_LABEL_PATTERN):
        for line in lines:
            if not label_pattern.search(line):
                continue
            if label_pattern is _GENERIC_TOTAL_LABEL_PATTERN and not (
                re.search(r"(?:₹|INR|Rs\.?)", line, re.IGNORECASE) or re.search(r"\d+\.\d{1,2}", line)
            ):
                continue
            amounts = _AMOUNT_PATTERN.findall(line)
            if amounts:
                amount = Decimal(amounts[-1].replace(",", "")).quantize(Decimal("0.01"))
                return f"{amount:.2f}"
    return None


def _find_tesseract() -> str:
    configured_path = os.environ.get("TESSERACT_CMD")
    if configured_path:
        return configured_path

    executable = shutil.which("tesseract")
    if executable:
        return executable

    candidates = (
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tesseract-OCR" / "tesseract.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe",
    )
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    raise RuntimeError("The local OCR engine was not found. Install Tesseract or set TESSERACT_CMD.")
