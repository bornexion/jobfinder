"""Local ChatGPT authorization. Credential payloads never leave this module."""

import base64
import codecs
import hashlib
import json
import os
import re
import secrets
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode

import httpx
import jwt
from cryptography.fernet import Fernet
from filelock import FileLock, Timeout
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from .models import ProviderConnection, User
from .ports import PlanAuthorizationProvider

ISSUER = "https://auth.openai.com"
RESOURCE = "https://api.openai.com/v1"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
REQUIRED = {"resource.invoke", "chatgpt.tokens.use.direct"}
TEST_PROMPT = "Say exactly: Hello, world!"
MAX_STREAM_BYTES = 262144
MAX_CATALOG_BYTES = 2 * 1024 * 1024
MAX_OUTPUT_CHARS = 4096
RECORD_LOCK_TIMEOUT = 1


class AuthorizationFailure(Exception):
    pass


class ConnectionBusy(Exception):
    pass


class InferenceFailure(Exception):
    def __init__(self, code="provider_unavailable"):
        self.code = code


class OpenAIPlanProvider:
    def catalog(self, access_token: str) -> list[dict]:
        deadline = time.monotonic() + 20
        with httpx.Client(timeout=10, follow_redirects=False) as client:
            with client.stream("GET", f"{RESOURCE}/models", headers={"Authorization": f"Bearer {access_token}"}) as response:
                response.raise_for_status()
                raw = bytearray()
                for chunk in response.iter_bytes():
                    raw.extend(chunk)
                    if len(raw) > MAX_CATALOG_BYTES or time.monotonic() > deadline:
                        raise InferenceFailure("invalid_provider_data")
        models = json.loads(raw)["models"]
        if not isinstance(models, list):
            raise InferenceFailure("invalid_provider_data")
        visible = []
        for model in models:
            if not isinstance(model, dict):
                raise InferenceFailure("invalid_provider_data")
            if model.get("visibility") != "list":
                continue
            if any(not isinstance(model.get(key), str) or not model[key].strip() or len(model[key]) > 200 for key in ("slug", "display_name")):
                raise InferenceFailure("invalid_provider_data")
            if any(item["slug"] == model["slug"] for item in visible):
                raise InferenceFailure("invalid_provider_data")
            visible.append({key: model[key] for key in ("slug", "display_name")})
        return visible

    def test_inference(self, access_token: str, model: str) -> str:
        return self._stream(access_token, model, TEST_PROMPT)[0]

    def search(self, access_token: str, model: str, prompt: str) -> tuple[str, set[str]]:
        return self._stream(access_token, model, prompt, search=True)

    def _stream(self, access_token: str, model: str, prompt: str, search=False) -> tuple[str, set[str]]:
        deadline = time.monotonic() + (60 if search else 45)
        output, buffer, size = "", "", 0
        from .job_search import SearchProvenance
        sources = SearchProvenance()
        web_used = False
        completed_items = []
        event_data = []
        decoder = codecs.getincrementaldecoder("utf-8")("strict")
        payload = {"model": model, "input": [{"role": "user", "content": prompt}], "store": False, "stream": True}
        if search:
            rules, data = prompt.split('DATA:\n', 1)
            payload['input'] = [{'role': 'developer', 'content': rules}, {'role': 'user', 'content': data}]
            payload.update(tools=[{"type": "web_search"}], include=["web_search_call.action.sources"], tool_choice="required")
        with httpx.Client(timeout=10, follow_redirects=False) as client:
            with client.stream("POST", f"{RESOURCE}/responses", headers={"Authorization": f"Bearer {access_token}"},
                               json=payload) as response:
                response.raise_for_status()
                content_type = response.headers.get("content-type")
                if content_type is not None and content_type.split(";", 1)[0].strip().lower() != "text/event-stream":
                    raise InferenceFailure("invalid_provider_data")
                # Parse SSE at blank lines, including multi-line data and CRLF framing.
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > (1048576 if search else MAX_STREAM_BYTES) or time.monotonic() > deadline:
                        raise InferenceFailure("response_limit")
                    buffer += decoder.decode(chunk)
                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        line = line.removesuffix("\r")
                        if line.startswith("data:"):
                            event_data.append(line[5:].lstrip(" "))
                        elif not line and event_data:
                            event = json.loads("\n".join(event_data)); event_data.clear()
                            if not isinstance(event, dict) or not isinstance(event.get("type"), str):
                                raise InferenceFailure("invalid_provider_data")
                            kind = event["type"]
                            if kind in ("response.failed", "response.incomplete", "error"):
                                raise InferenceFailure("inference_failed")
                            if search and kind == "response.output_item.done":
                                if not isinstance(event.get("item"), dict):
                                    raise InferenceFailure("invalid_provider_data")
                                completed_items.append(event["item"])
                                if len(completed_items) > 128:
                                    raise InferenceFailure("response_limit")
                            if kind == "response.output_text.delta":
                                if not isinstance(event.get("delta"), str):
                                    raise InferenceFailure("invalid_provider_data")
                                output += event["delta"]
                                if len(output) > (65536 if search else MAX_OUTPUT_CHARS):
                                    raise InferenceFailure("response_limit")
                            if kind == "response.completed":
                                if not output.strip() or not isinstance(event.get("response"), dict) or event["response"].get("status") != "completed":
                                    raise InferenceFailure("invalid_provider_data")
                                if search:
                                    items = event['response'].get('output', [])
                                    if not isinstance(items, list):
                                        raise InferenceFailure('invalid_provider_data')
                                    items = completed_items + items
                                    for item in items:
                                        if not isinstance(item, dict):
                                            raise InferenceFailure('invalid_provider_data')
                                        if item.get('type') == 'web_search_call' and item.get('status') == 'completed':
                                            web_used = True
                                            action = item.get('action') or {}
                                            if action.get('type') == 'open_page' and isinstance(action.get('url'), str) and not action.get('error') and not item.get('error'):
                                                sources.record(action['url'], opened=True)
                                            for source in action.get('sources', []):
                                                if isinstance(source, dict) and isinstance(source.get('url'), str):
                                                    try:
                                                        sources.record(source['url'])
                                                    except ValueError:
                                                        pass
                                        if item.get('type') == 'message':
                                            for content in item.get('content', []):
                                                for citation in content.get('annotations', []):
                                                    if citation.get('type') == 'url_citation':
                                                        try:
                                                            sources.record(citation['url'])
                                                        except (ValueError, KeyError):
                                                            pass
                                    if not web_used:
                                        raise InferenceFailure('web_search_unavailable')
                                return output, sources
        raise InferenceFailure("stream_interrupted")

    def exchange(self, fields: dict) -> dict:
        with httpx.Client(timeout=20, follow_redirects=False) as client:
            response = client.post(f"{ISSUER}/api/accounts/oauth/token", data=fields)
            response.raise_for_status()
            return response.json()

    def identity(self, token: str, client_id: str, nonce: str | None) -> dict:
        # Discovery and keys are fetched only from the provider, never callback input.
        with httpx.Client(timeout=20, follow_redirects=False) as client:
            metadata = client.get(f"{ISSUER}/.well-known/openid-configuration")
            metadata.raise_for_status()
            metadata = metadata.json()
            from urllib.parse import urlparse
            uri = urlparse(metadata["jwks_uri"])
            if metadata["issuer"] != ISSUER or uri.scheme != "https" or uri.hostname != "auth.openai.com":
                raise AuthorizationFailure()
            response = client.get(metadata["jwks_uri"])
            response.raise_for_status()
            header = jwt.get_unverified_header(token)
            keys = [key for key in response.json()["keys"] if key.get("kid") == header.get("kid")]
            if len(keys) != 1:
                raise AuthorizationFailure()
            claims = jwt.decode(token, jwt.PyJWK.from_dict(keys[0]).key, algorithms=["RS256"],
                                issuer=ISSUER, audience=client_id,
                                options={"require": ["exp", "iat", "iss", "aud", "sub"]})
            if not isinstance(claims["sub"], str) or not claims["sub"]:
                raise AuthorizationFailure()
            if nonce is not None and not secrets.compare_digest(claims.get("nonce", ""), nonce):
                raise AuthorizationFailure()
            return claims


class ChatGPTConnections:
    def __init__(self, sessions, directory: str, provider: PlanAuthorizationProvider | None = None):
        self.sessions = sessions
        self.directory = Path(directory)
        self.provider = provider or OpenAIPlanProvider()

    def _vault(self):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = self.directory / "installation.json"
        with FileLock(str(self.directory / "installation.lock"), timeout=RECORD_LOCK_TIMEOUT):
            if not path.exists():
                data = {"key": Fernet.generate_key().decode(), "host_id": f"urn:uuid:{uuid.uuid4()}"}
                temporary = self.directory / f"{uuid.uuid4()}.tmp"
                fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w") as output:
                    json.dump(data, output)
                    output.flush()
                    os.fsync(output.fileno())
                os.replace(temporary, path)
            data = json.loads(path.read_text())
        return Fernet(data["key"]), data["host_id"]

    @contextmanager
    def _record(self, user_id):
        # User row exists before a connection does. Lock it across refresh, callback,
        # start and disconnect, including across API/callback worker processes.
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            with FileLock(str(self.directory / f"user-{user_id}.lock"), timeout=RECORD_LOCK_TIMEOUT), self.sessions() as db:
                if not db.scalar(select(User).where(User.id == user_id).with_for_update(nowait=True)):
                    raise AuthorizationFailure()
                record = db.get(ProviderConnection, user_id)
                cipher, host_id = self._vault()
                data = json.loads(cipher.decrypt(record.protected_data.encode())) if record else {}
                yield data, host_id
                encrypted = cipher.encrypt(json.dumps(data).encode()).decode()
                if record:
                    record.protected_data = encrypted
                else:
                    db.add(ProviderConnection(user_id=user_id, protected_data=encrypted))
                db.commit()
        except Timeout:
            raise ConnectionBusy() from None
        except OperationalError as error:
            if getattr(error.orig, "sqlstate", None) == "55P03" or getattr(error.orig, "sqlite_errorcode", None) in (5, 6):
                raise ConnectionBusy() from None
            raise

    def start(self, user_id):
        with self._record(user_id) as (data, host_id):
            if data.get("access_token") and data.get("error") == "reauthorization_required":
                data["access_rejected"] = True
            verifier = secrets.token_urlsafe(48)
            state = f"{user_id}.{secrets.token_urlsafe(32)}"
            pending = {"state": state, "nonce": secrets.token_urlsafe(32), "verifier": verifier,
                       "expires": time.time() + 600, "client_id": data.get("client_id") or data.get("issued_client_id"),
                       "subject": data.get("subject"), "redirect_uri": "http://127.0.0.1:1455/auth/callback"}
            data["pending"] = pending
            data.pop("error", None)
            params = {"client_id": pending["client_id"] or "dynamic_agent_client", "ext_agent_host_id": host_id,
                      "response_type": "code", "redirect_uri": pending["redirect_uri"], "scope": SCOPES,
                      "resource": RESOURCE, "state": state, "nonce": pending["nonce"],
                      "code_challenge_method": "S256",
                      "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()}
            if not pending["client_id"]:
                params["agent_name_hint"] = "Jobfinder"
            # Do not send ID-token hints through browser-facing application responses.
            return f"{ISSUER}/api/accounts/authorize?{urlencode(params)}"

    def _tokens(self, tokens, client_id, nonce, subject=None, previous=None, claims=None):
        claims = claims or self.provider.identity(tokens["id_token"], client_id, nonce)
        if subject and claims["sub"] != subject:
            raise AuthorizationFailure()
        if tokens.get("token_type", "").lower() != "bearer" or not tokens.get("access_token"):
            raise AuthorizationFailure()
        scopes = tokens.get("scope")
        if scopes is None and previous is not None:
            scopes = " ".join(previous["scopes"])
        if not isinstance(scopes, str):
            scopes = ""
        return {"client_id": client_id, "subject": claims["sub"], "email": claims.get("email", ""),
                "id_token": tokens["id_token"], "access_token": tokens["access_token"],
                "refresh_token": tokens.get("refresh_token") or (previous or {}).get("refresh_token"),
                "scopes": scopes.split(), "expires": time.time() + max(0, int(tokens["expires_in"]))}

    def callback(self, params):
        state = params.get("state", "")
        match = re.fullmatch(r"([1-9][0-9]{0,9})\.[A-Za-z0-9_-]{43}", state, flags=re.ASCII) if isinstance(state, str) else None
        if not match or int(match[1]) > 2147483647:
            raise AuthorizationFailure()
        user_id = int(match[1])
        success = False
        with self._record(user_id) as (data, _):
            pending = data.get("pending")
            if not pending or not secrets.compare_digest(pending["state"], state):
                raise AuthorizationFailure()
            data.pop("pending")  # One use, including failed and declined callbacks.
            try:
                if pending["expires"] < time.time() or params.get("error") or not params.get("code"):
                    raise AuthorizationFailure()
                client_id = params.get("client_id") or pending["client_id"]
                if not client_id or client_id == "dynamic_agent_client" or (pending["client_id"] and client_id != pending["client_id"]):
                    raise AuthorizationFailure()
                # Registration survives code-exchange failure; it is not a verified
                # identity or usable connection until the entire flow succeeds.
                if not pending["client_id"]:
                    data["issued_client_id"] = client_id
                tokens = self.provider.exchange({"grant_type": "authorization_code", "client_id": client_id,
                    "code": params["code"], "code_verifier": pending["verifier"],
                    "redirect_uri": pending["redirect_uri"], "resource": RESOURCE})
                validated = self._tokens(tokens, client_id, pending["nonce"], pending["subject"])
                data.update(validated)
                data.pop("access_rejected", None)
                data.pop("issued_client_id", None)
                data.pop("error", None)
                success = True
            except Exception:
                # Never echo upstream responses, tokens, codes or validation errors.
                data["error"] = "authorization_failed"
        if not success:
            raise AuthorizationFailure()

    def status(self, user_id):
        with self._record(user_id) as (data, _):
            if data.get("pending") and data["pending"]["expires"] < time.time():
                data.pop("pending")
                data["error"] = "authorization_expired"
            connected = bool(data.get("access_token")) and data.get("expires", 0) > time.time() and not data.get("access_rejected") and data.get("error") != "reauthorization_required"
            return {"connected": connected and REQUIRED.issubset(data.get("scopes", [])),
                    "identity_verified": bool(data.get("subject")),
                    "plan_permission": bool(data.get("access_token")) and REQUIRED.issubset(data.get("scopes", [])),
                    "pending": bool(data.get("pending")), "error": data.get("error"),
                    "email": data.get("email", "")}

    def refresh(self, user_id):
        with self._record(user_id) as (data, _):
            if not data.get("refresh_token"):
                raise AuthorizationFailure()
            try:
                tokens = self.provider.exchange({"grant_type": "refresh_token", "client_id": data["client_id"],
                                                "refresh_token": data["refresh_token"], "resource": RESOURCE})
                # A refresh may omit an ID token; the saved identity remains validated.
                tokens.setdefault("id_token", data["id_token"])
                claims = {"sub": data["subject"], "email": data["email"]} if tokens["id_token"] == data["id_token"] else None
                validated = self._tokens(tokens, data["client_id"], None, data["subject"], data, claims)
                data.update(validated)
                data.pop("access_rejected", None)
                data.pop("error", None)
            except Exception as error:
                rejected = isinstance(error, (AuthorizationFailure, jwt.PyJWTError))
                if isinstance(error, httpx.HTTPStatusError):
                    try:
                        oauth_error = error.response.json().get("error")
                    except (ValueError, AttributeError):
                        oauth_error = None
                    rejected = error.response.status_code in (401, 403) or (
                        error.response.status_code == 400 and oauth_error in (
                            "invalid_grant", "invalid_token", "access_denied", "unauthorized_client"))
                if rejected:
                    for key in ("access_token", "refresh_token", "id_token"):
                        data.pop(key, None)
                    data["error"] = "reauthorization_required"
                else:
                    # Failed transport and temporary provider errors do not revoke
                    # the last validated token set or prove it is unusable.
                    data["error"] = "refresh_retryable"

    def disconnect(self, user_id):
        with self._record(user_id) as (data, _):
            # Retain validated account/client mapping for later reauthorization.
            for key in ("access_token", "refresh_token", "id_token", "pending", "error", "selected_model", "access_rejected"):
                data.pop(key, None)

    def _usable(self, data):
        if not data.get("access_token") or data.get("access_rejected") or data.get("error") == "reauthorization_required":
            raise InferenceFailure("authorization_required")
        if not REQUIRED.issubset(data.get("scopes", [])):
            raise InferenceFailure("plan_permission_required")
        if data.get("expires", 0) <= time.time():
            raise InferenceFailure("access_expired")

    def _operation(self, user_id, operation, model=None, prompt=None):
        failure = None
        result = None
        with self._record(user_id) as (data, _):
            try:
                self._usable(data)
                models = self.provider.catalog(data["access_token"])
                available = {item["slug"] for item in models}
                if data.get("selected_model") not in available:
                    data.pop("selected_model", None)
                if operation == "select":
                    if model not in available:
                        raise InferenceFailure("model_unavailable")
                    data["selected_model"] = model
                if operation in ("test", "search"):
                    selected = data.get("selected_model")
                    if not selected:
                        raise InferenceFailure("model_required")
                    self._usable(data)
                    if operation == 'search':
                        result = self.provider.search(data['access_token'], selected, prompt)
                    else:
                        result = {"model": selected, "output": self.provider.test_inference(data["access_token"], selected), "completed": True}
                else:
                    result = {"models": models, "selected_model": data.get("selected_model")}
            except InferenceFailure as error:
                failure = error
            except httpx.HTTPStatusError as error:
                code = "authorization_required" if error.response.status_code == 401 else "usage_or_permission_denied" if error.response.status_code in (403, 429) else "provider_unavailable"
                if error.response.status_code == 401:
                    data["access_rejected"] = True
                    data["error"] = "reauthorization_required"
                failure = InferenceFailure(code)
            except httpx.TimeoutException:
                failure = InferenceFailure("request_timeout")
            except httpx.HTTPError:
                failure = InferenceFailure("provider_unavailable")
            except Exception:
                failure = InferenceFailure("invalid_provider_data")
        if failure:
            raise failure
        return result

    def catalog(self, user_id):
        return self._operation(user_id, "catalog")

    def select_model(self, user_id, model):
        return self._operation(user_id, "select", model)

    def test(self, user_id):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            with FileLock(str(self.directory / f"inference-{user_id}.lock"), timeout=0):
                return self._operation(user_id, "test")
        except Timeout:
            raise InferenceFailure("test_in_progress") from None

    def search(self, user_id, prompt):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            with FileLock(str(self.directory / f'inference-{user_id}.lock'), timeout=0):
                return self._operation(user_id, 'search', prompt=prompt)
        except Timeout:
            raise InferenceFailure('search_in_progress') from None
