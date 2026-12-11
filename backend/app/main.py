import hashlib
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import Cookie, Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse, Response as RawResponse
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession, sessionmaker

from .adapters import LocalFileStore
from .application import extract_resume_text, hash_password, store_pdf, verify_password
from .domain import InvalidPdf, MAX_PDF_BYTES
from .models import Base, Resume, SearchPreferences, Session, User
from .chatgpt import AuthorizationFailure, ChatGPTConnections, ConnectionBusy, InferenceFailure
from .job_search import MAX_CONTEXT, SearchRequest, build_prompt, classify

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./jobfinder.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
store = LocalFileStore(os.getenv("RESUME_DIR", "./resumes"))
Base.metadata.create_all(engine)
app = FastAPI()
callback_app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
connections = ChatGPTConnections(SessionLocal, os.getenv("PROVIDER_SECRET_DIR", "./provider-secrets"))


@app.exception_handler(ConnectionBusy)
async def connection_busy(request: Request, error: ConnectionBusy):
    return JSONResponse({"detail": "connection_busy"}, status_code=409,
                        headers={"Retry-After": "1", "Cache-Control": "private, no-store"})


@callback_app.exception_handler(ConnectionBusy)
async def callback_busy(request: Request, error: ConnectionBusy):
    return RawResponse("Connection busy. Wait briefly, then reload this callback page to retry. / Conexión ocupada. Espera un momento y recarga esta página de retorno para reintentar.",
                       status_code=409, media_type="text/plain", headers={"Retry-After": "1", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "Content-Security-Policy": "default-src 'none'"})


@app.middleware("http")
async def private_connection_responses(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/connections/") or request.url.path == '/api/job-search':
        response.headers["Cache-Control"] = "private, no-store"
    return response


class ModelSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str = Field(min_length=1, max_length=200)


class ConnectionTest(BaseModel):
    model_config = ConfigDict(extra="forbid")


def inference_operation(operation):
    try:
        return operation()
    except InferenceFailure as error:
        status = 409 if error.code in ("authorization_required", "plan_permission_required", "access_expired", "model_required", "model_unavailable", "test_in_progress", "search_in_progress") else 502
        raise HTTPException(status, error.code) from None


def db_session():
    with SessionLocal() as db:
        yield db


def current_user(session: str | None = Cookie(default=None), db: DbSession = Depends(db_session)) -> User:
    token_hash = hashlib.sha256((session or "").encode()).hexdigest()
    record = db.get(Session, token_hash)
    if not record or record.expires_at.replace(tzinfo=timezone.utc) <= datetime.now(timezone.utc):
        raise HTTPException(401, "Authentication required")
    user = db.get(User, record.user_id)
    if not user:
        raise HTTPException(401, "Authentication required")
    return user


@app.get("/api/connections/chatgpt/models")
def chatgpt_models(user: User = Depends(current_user)):
    return inference_operation(lambda: connections.catalog(user.id))


@app.put("/api/connections/chatgpt/model")
def select_chatgpt_model(selection: ModelSelection, user: User = Depends(current_user)):
    return inference_operation(lambda: connections.select_model(user.id, selection.model))


@app.post("/api/connections/chatgpt/test")
def test_chatgpt(body: ConnectionTest, user: User = Depends(current_user)):
    return inference_operation(lambda: connections.test(user.id))


@app.get("/api/connections/chatgpt")
def chatgpt_status(response: Response, user: User = Depends(current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    return connections.status(user.id)


@app.post("/api/connections/chatgpt/start")
def start_chatgpt(response: Response, user: User = Depends(current_user)):
    import httpx
    try:
        # The callback must be listening before an authorization URL is issued.
        health = httpx.get(os.getenv("CALLBACK_INTERNAL_URL", "http://127.0.0.1:1455") + "/health", timeout=3)
        health.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(503, "Local ChatGPT callback unavailable") from None
    response.headers["Cache-Control"] = "private, no-store"
    return {"authorization_url": connections.start(user.id)}


@app.post("/api/connections/chatgpt/refresh")
def refresh_chatgpt(response: Response, user: User = Depends(current_user)):
    try:
        connections.refresh(user.id)
    except AuthorizationFailure:
        raise HTTPException(409, "ChatGPT reauthorization required") from None
    response.headers["Cache-Control"] = "private, no-store"
    return connections.status(user.id)


@app.delete("/api/connections/chatgpt")
def disconnect_chatgpt(response: Response, user: User = Depends(current_user)):
    connections.disconnect(user.id)
    response.headers["Cache-Control"] = "private, no-store"
    return {**connections.status(user.id), "remote_revocation_confirmed": False}


@callback_app.get("/health")
def callback_health():
    return {"ready": True}


@callback_app.get("/auth/callback")
def chatgpt_callback(request: Request):
    headers = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "Content-Security-Policy": "default-src 'none'"}
    try:
        if request.headers.get("host") != "127.0.0.1:1455":
            raise AuthorizationFailure()
        if len(request.query_params) != len(request.query_params.multi_items()):
            raise AuthorizationFailure()
        connections.callback(dict(request.query_params))
    except AuthorizationFailure:
        return RawResponse("Authorization failed. Return to Jobfinder and retry. / La autorización falló. Vuelve a Jobfinder e inténtalo de nuevo.", status_code=400, media_type="text/plain", headers=headers)
    return RawResponse("Authorization verified. Return to Jobfinder and refresh connection status to check plan permission. / Autorización verificada. Vuelve a Jobfinder y actualiza el estado para comprobar los permisos del plan.", media_type="text/plain", headers=headers)


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=256)


class ProfileInput(BaseModel):
    country: str = Field(max_length=120)
    comments: str = Field(max_length=10000)
    instructions: str = Field(max_length=10000)


class ContextResume(BaseModel):
    id: int
    filename: str
    role: Literal["official", "supporting"]
    status: Literal["available", "empty", "unavailable"]
    text: str


class PreferencesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    modality: Literal["", "remote", "hybrid", "on-site"] = ""
    city: str = Field(default="", max_length=120)
    schedule: Literal["", "full-time", "hourly"] = ""
    contract: Literal["", "permanent", "services"] = ""
    language: Literal["", "spanish", "english"] = ""
    threshold: int | None = Field(default=None, ge=0, le=100, strict=True)
    expression: dict | None = None

    @field_validator("expression")
    @classmethod
    def validate_expression(cls, value):
        if value is None:
            return None
        stack = [(value, 1)]
        count = 0
        while stack:
            node, depth = stack.pop()
            count += 1
            if count > 50 or depth > 5 or not isinstance(node, dict):
                raise ValueError("Expression exceeds limits or contains an invalid node")
            if node.get("type") == "tag":
                if set(node) != {"type", "value"} or not isinstance(node["value"], str) or not node["value"].strip() or len(node["value"]) > 100:
                    raise ValueError("Tags must contain 1 to 100 characters")
            elif node.get("type") == "group":
                if depth > 4:
                    raise ValueError("Groups may have at most three nested levels")
                if set(node) != {"type", "items", "operators"} or not isinstance(node["items"], list) or not isinstance(node["operators"], list):
                    raise ValueError("Invalid group")
                items, operators = node["items"], node["operators"]
                if not items or len(operators) != len(items) - 1 or any(op not in ("AND", "OR") for op in operators):
                    raise ValueError("Groups require items and an AND/OR operator between each pair")
                stack.extend((item, depth + 1) for item in items)
            else:
                raise ValueError("Invalid expression node")
        if value.get("type") != "group":
            raise ValueError("Expression must be a group")
        return value


def preferences_for(user: User, db: DbSession) -> PreferencesInput:
    record = db.get(SearchPreferences, user.id)
    return PreferencesInput.model_validate_json(record.data) if record else PreferencesInput()


class SearchContext(BaseModel):
    country: str
    comments: str
    instructions: str
    resumes: list[ContextResume]
    preferences: PreferencesInput


def profile(user: User):
    return {"email": user.email, "country": user.country, "comments": user.comments,
            "instructions": user.instructions, "official_resume_id": user.official_resume_id}


@app.post("/api/register", status_code=201)
def register(credentials: Credentials, db: DbSession = Depends(db_session)):
    user = User(email=credentials.email.lower(), password_hash=hash_password(credentials.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered")
    return {"message": "Account created"}


@app.post("/api/login")
def login(credentials: Credentials, response: Response, db: DbSession = Depends(db_session)):
    user = db.scalar(select(User).where(User.email == credentials.email.lower()))
    if not user or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(401, "Invalid credentials")
    token = secrets.token_urlsafe(32)
    db.add(Session(token_hash=hashlib.sha256(token.encode()).hexdigest(), user_id=user.id,
                   expires_at=datetime.now(timezone.utc) + timedelta(days=7)))
    db.commit()
    response.set_cookie("session", token, httponly=True, samesite="strict", secure=os.getenv("COOKIE_SECURE", "false").lower() == "true", max_age=604800, path="/")
    return profile(user)


@app.post("/api/logout")
def logout(response: Response, session: str | None = Cookie(default=None), db: DbSession = Depends(db_session)):
    record = db.get(Session, hashlib.sha256((session or "").encode()).hexdigest())
    if record:
        db.delete(record)
        db.commit()
    response.delete_cookie("session", path="/")
    return {"message": "Signed out"}


@app.get("/api/profile")
def get_profile(user: User = Depends(current_user)):
    return profile(user)


@app.get("/api/search-preferences", response_model=PreferencesInput)
def get_preferences(response: Response, user: User = Depends(current_user), db: DbSession = Depends(db_session)):
    response.headers["Cache-Control"] = "private, no-store"
    return preferences_for(user, db)


@app.put("/api/search-preferences", response_model=PreferencesInput)
def save_preferences(data: PreferencesInput, response: Response, user: User = Depends(current_user), db: DbSession = Depends(db_session)):
    record = db.get(SearchPreferences, user.id)
    if record is None:
        record = SearchPreferences(user_id=user.id, data=data.model_dump_json())
        db.add(record)
    else:
        record.data = data.model_dump_json()
    db.commit()
    response.headers["Cache-Control"] = "private, no-store"
    return data


@app.put("/api/profile")
def update_profile(data: ProfileInput, user: User = Depends(current_user), db: DbSession = Depends(db_session)):
    user.country, user.comments, user.instructions = data.country, data.comments, data.instructions
    db.commit()
    return profile(user)


def owned_resume(resume_id: int, user: User, db: DbSession) -> Resume:
    resume = db.scalar(select(Resume).where(Resume.id == resume_id, Resume.owner_id == user.id))
    if not resume:
        raise HTTPException(404, "Resume not found")
    return resume


def resume_data(resume: Resume, user: User):
    return {"id": resume.id, "filename": resume.filename, "status": resume.status, "origin": resume.origin,
            "uploaded_at": resume.uploaded_at, "effective_date": resume.effective_date,
            "official": resume.id == user.official_resume_id}


@app.get("/api/resumes")
def list_resumes(user: User = Depends(current_user), db: DbSession = Depends(db_session)):
    return [resume_data(r, user) for r in db.scalars(select(Resume).where(Resume.owner_id == user.id).order_by(Resume.id))]


@app.get("/api/search-context", response_model=SearchContext)
def search_context(response: Response, user: User = Depends(current_user), db: DbSession = Depends(db_session)):
    response.headers["Cache-Control"] = "private, no-store"
    return assemble_search_context(user, db)


def assemble_search_context(user: User, db: DbSession, bounded=False):
    resumes = list(db.scalars(select(Resume).where(Resume.owner_id == user.id, Resume.status == "current").order_by(Resume.id)))
    official = next((r for r in resumes if r.id == user.official_resume_id), None)
    if official is None:
        raise HTTPException(409, 'official_resume_required' if bounded else "An official resume is required")
    items = []
    deadline = time.monotonic() + 25
    length = 0
    for resume in [official] + [r for r in resumes if r.id != official.id]:
        if bounded and time.monotonic() > deadline:
            raise HTTPException(409, 'context_limit')
        status, text = extract_resume_text(store, resume.storage_key)
        length += len(text)
        if bounded and length > MAX_CONTEXT:
            raise HTTPException(409, 'context_limit')
        items.append(ContextResume(id=resume.id, filename=resume.filename,
                                   role="official" if resume.id == official.id else "supporting",
                                   status=status, text=text))
    return SearchContext(country=user.country, comments=user.comments, instructions=user.instructions, resumes=items, preferences=preferences_for(user, db))


@app.post('/api/job-search')
def job_search(body: SearchRequest, user: User = Depends(current_user), db: DbSession = Depends(db_session)):
    if not user.country.strip():
        raise HTTPException(409, 'country_required')
    if not user.official_resume_id:
        raise HTTPException(409, 'official_resume_required')
    context = assemble_search_context(user, db, bounded=True)
    if context.resumes[0].status != 'available' or not context.resumes[0].text.strip():
        raise HTTPException(409, 'official_resume_unreadable')
    try:
        prompt = build_prompt(context.model_dump(), body)
    except ValueError:
        raise HTTPException(409, 'context_limit') from None
    output, sources = inference_operation(lambda: connections.search(user.id, prompt))
    try:
        return classify(output, sources, context.model_dump(), body)
    except (ValueError, TypeError, KeyError):
        raise HTTPException(502, 'invalid_provider_data') from None


@app.post("/api/resumes", status_code=201)
async def upload_resume(file: UploadFile = File(...), user: User = Depends(current_user), db: DbSession = Depends(db_session)):
    if not file.filename or not file.filename.lower().endswith(".pdf") or file.content_type != "application/pdf":
        raise HTTPException(400, "File must be a PDF")
    data = await file.read(MAX_PDF_BYTES + 1)
    key = secrets.token_hex(32)
    try:
        store_pdf(store, key, data)
    except InvalidPdf as exc:
        raise HTTPException(400, exc.reason)
    resume = Resume(owner_id=user.id, storage_key=key, filename=Path(file.filename.replace("\\", "/")).name[:255])
    db.add(resume)
    try:
        db.commit()
    except Exception:
        store.delete(key)
        raise
    return resume_data(resume, user)


@app.get("/api/resumes/{resume_id}")
def download_resume(resume_id: int, user: User = Depends(current_user), db: DbSession = Depends(db_session)):
    resume = owned_resume(resume_id, user, db)
    return RawResponse(store.get(resume.storage_key), media_type="application/pdf", headers={"Content-Disposition": "attachment", "Cache-Control": "private, no-store"})


@app.put("/api/resumes/{resume_id}/official")
def select_official(resume_id: int, user: User = Depends(current_user), db: DbSession = Depends(db_session)):
    resume = owned_resume(resume_id, user, db)
    user.official_resume_id = resume.id
    db.commit()
    return profile(user)
