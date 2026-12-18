import hashlib
import re
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "oriva_8092.sqlite3"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthPayload(BaseModel):
    email: str
    password: str
    username: Optional[str] = None
    role: Optional[str] = "Researcher / Admin"


def init_users_table() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(DB_PATH)) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS oriva_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                username TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'Researcher / Admin',
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000
    ).hex()
    return f"{salt}${digest}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt, expected = stored.split("$", 1)
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000
        ).hex()
        return secrets.compare_digest(actual, expected)
    except Exception:
        return False


@router.post("/api/auth/signup")
def signup(payload: AuthPayload):
    init_users_table()
    email = (payload.email or "").strip().lower()
    password = payload.password or ""
    if not EMAIL_RE.match(email):
        return {"ok": False, "error": "Invalid email address."}
    if len(password) < 4:
        return {"ok": False, "error": "Password must be at least 4 characters."}

    username = (payload.username or "").strip() or email.split("@")[0]
    role = (payload.role or "Researcher / Admin").strip()
    now_iso = datetime.now().isoformat(timespec="seconds")
    pw_hash = _hash_password(password)

    with sqlite3.connect(str(DB_PATH)) as conn:
        exists = conn.execute(
            "SELECT 1 FROM oriva_users WHERE email = ?", (email,)
        ).fetchone()
        if exists:
            return {"ok": False, "error": "Email already registered. Switch to Sign In."}
        conn.execute(
            """
            INSERT INTO oriva_users (email, username, role, password_hash, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (email, username, role, pw_hash, now_iso),
        )
        conn.commit()

    return {
        "ok": True,
        "user": {"email": email, "username": username, "role": role, "storage": "sqlite"},
    }


@router.post("/api/auth/login")
def login(payload: AuthPayload):
    init_users_table()
    email = (payload.email or "").strip().lower()
    password = payload.password or ""
    if not EMAIL_RE.match(email):
        return {"ok": False, "error": "Invalid email address."}
    if not password:
        return {"ok": False, "error": "Incorrect password."}

    with sqlite3.connect(str(DB_PATH)) as conn:
        row = conn.execute(
            "SELECT email, username, role, password_hash FROM oriva_users WHERE email = ?",
            (email,),
        ).fetchone()
        if not row:
            return {"ok": False, "error": "Invalid email or account not found."}
        if not _verify_password(password, row[3]):
            return {"ok": False, "error": "Incorrect password."}
        role = (payload.role or row[2] or "Researcher / Admin").strip()
        conn.execute("UPDATE oriva_users SET role = ? WHERE email = ?", (role, email))
        conn.commit()

    return {
        "ok": True,
        "user": {"email": row[0], "username": row[1], "role": role, "storage": "sqlite"},
    }
