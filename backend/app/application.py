import hashlib
import hmac
import logging
import multiprocessing
import secrets
import zlib
from io import BytesIO

from pypdf import PdfReader

from .domain import MAX_PDF_BYTES, validate_pdf
from .ports import FileStore

# Parser diagnostics can contain fragments of a private PDF.
logging.getLogger("pypdf").disabled = True


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return f"{salt}${digest}"


def verify_password(password: str, encoded: str) -> bool:
    return hmac.compare_digest(hash_password(password, encoded.split('$')[0]), encoded)


def store_pdf(store: FileStore, key: str, data: bytes) -> None:
    validate_pdf(data)
    store.put(key, data)


MAX_CONTEXT_PAGES = 100
MAX_CONTEXT_CHARACTERS = 100_000
MAX_DECODED_BYTES = 10 * 1024 * 1024
EXTRACTION_TIMEOUT_SECONDS = 10


def _extract_in_worker(data: bytes, connection) -> None:
    try:
        from pypdf import filters
        from pypdf.generic import ArrayObject, NullObject

        decoded_total = 0

        def bounded_decode(stream):
            nonlocal decoded_total
            names = stream.get('/Filter', ())
            if not isinstance(names, (list, tuple, ArrayObject)):
                names = (names,)
            params = stream.get('/DecodeParms')
            if params is not None and not isinstance(params, NullObject):
                raise ValueError('Unsupported stream parameters')
            remaining = MAX_DECODED_BYTES - decoded_total
            raw = stream._data
            if len(names) == 0:
                result = raw
            elif len(names) == 1 and names[0] in ('/FlateDecode', '/Fl'):
                decoder = zlib.decompressobj()
                result = decoder.decompress(raw, remaining + 1)
                if not decoder.eof or decoder.unconsumed_tail:
                    raise ValueError('Stream exceeds limit or is incomplete')
            else:
                raise ValueError('Unsupported stream filter')
            decoded_total += len(result)
            if decoded_total > MAX_DECODED_BYTES:
                raise ValueError('Decoded streams exceed limit')
            return result

        filters.decode_stream_data = bounded_decode
        reader = PdfReader(BytesIO(data))
        if len(reader.pages) > MAX_CONTEXT_PAGES:
            raise ValueError('Too many pages')
        chunks = []
        length = 0
        for page in reader.pages:
            chunk = page.extract_text() or ""
            length += len(chunk)
            if length > MAX_CONTEXT_CHARACTERS:
                raise ValueError('Text exceeds limit')
            chunks.append(chunk)
        text = "\n".join(chunks).strip()
        connection.send(("available", text) if text else ("empty", ""))
    except Exception:
        connection.send(("unavailable", ""))
    finally:
        connection.close()


def extract_resume_text(store: FileStore, key: str) -> tuple[str, str]:
    """Extract in a time-limited process with bounded decoded streams."""
    try:
        data = store.get(key)
        if len(data) > MAX_PDF_BYTES:
            return "unavailable", ""
        parent, child = multiprocessing.Pipe(duplex=False)
        process = multiprocessing.get_context('spawn').Process(target=_extract_in_worker, args=(data, child))
        try:
            process.start()
            child.close()
            if parent.poll(EXTRACTION_TIMEOUT_SECONDS):
                return parent.recv()
            return "unavailable", ""
        finally:
            child.close()
            parent.close()
            if process.is_alive():
                process.terminate()
            if process.pid is not None:
                process.join()
    except Exception:
        return "unavailable", ""
