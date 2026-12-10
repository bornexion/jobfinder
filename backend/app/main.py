import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Cookie, Depends, FastAPI, File, HTTPException, Response, UploadFile
from fastapi.responses import Response as RawResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession, sessionmaker

from .adapters import LocalFileStore
from .application import hash_password, store_pdf, verify_password
from .domain import InvalidPdf, MAX_PDF_BYTES
from .models import Base, Resume, Session, User

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./jobfinder.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
store = LocalFileStore(os.getenv("RESUME_DIR", "./resumes"))
Base.metadata.create_all(engine)
app = FastAPI()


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


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=256)


class ProfileInput(BaseModel):
    country: str = Field(max_length=120)
    comments: str = Field(max_length=10000)
    instructions: str = Field(max_length=10000)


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
