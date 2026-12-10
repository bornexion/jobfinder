from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader


MAX_PDF_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class InvalidPdf(ValueError):
    reason: str


def validate_pdf(data: bytes) -> None:
    if len(data) > MAX_PDF_BYTES:
        raise InvalidPdf("File exceeds the 10 MB limit")
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-1024:]:
        raise InvalidPdf("File must be a valid PDF")
    try:
        reader = PdfReader(BytesIO(data), strict=True)
        if reader.is_encrypted or len(reader.pages) == 0:
            raise InvalidPdf("File must be a valid PDF")
        for page in reader.pages:
            _ = page.mediabox
    except Exception:
        raise InvalidPdf("File must be a valid PDF") from None
