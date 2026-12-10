"""Local ChatGPT authorization. Credential payloads never leave this module."""

import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode

import httpx
import jwt
from cryptography.fernet import Fernet
from filelock import FileLock
from sqlalchemy import select

from .models import ProviderConnection, User
from .ports import PlanAuthorizationProvider

ISSUER = "https://auth.openai.com"
RESOURCE = "https://api.openai.com/v1"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
REQUIRED = {"resource.invoke", "chatgpt.tokens.use.direct"}


class AuthorizationFailure(Exception):
    pass


class OpenAIPlanProvider:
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
        self.lock = threading.RLock()

    def _vault(self):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = self.directory / "installation.json"
        with FileLock(str(self.directory / "installation.lock")):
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
        with self.lock, FileLock(str(self.directory / f"user-{user_id}.lock")), self.sessions() as db:
            if not db.scalar(select(User).where(User.id == user_id).with_for_update()):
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

    def start(self, user_id):
        with self._record(user_id) as (data, host_id):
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
            connected = bool(data.get("access_token")) and data.get("expires", 0) > time.time()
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
            for key in ("access_token", "refresh_token", "id_token", "pending", "error"):
                data.pop(key, None)
