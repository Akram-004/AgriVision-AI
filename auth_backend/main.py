"""Run with: python -m uvicorn auth_backend.main:app --host 127.0.0.1 --port 8001 --no-proxy-headers"""
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock, BoundedSemaphore
import os, secrets
from . import google_login
from .challenges import Challenges, ready, mac, send_code
from fastapi.responses import RedirectResponse
import re
import time
from urllib.parse import urlsplit

from fastapi import FastAPI, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .db import MySQLStore, DatabaseUnavailable, DuplicateEmail
from .security import hash_password, verify_password, new_token, token_digest, SESSION_SECONDS

COOKIE = "agrivision_session"
COOKIE_PATH = "/api/auth"
FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
# Verify a dummy hash for an unknown account, to avoid a cheap timing signal.
DUMMY_HASH = hash_password("not-a-real-login-" + new_token())
HASH_SLOTS = BoundedSemaphore(2)  # maximum two concurrent expensive password checks


def clean_email(email: str) -> str:
    email = email.strip().casefold()
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter a valid email address.")
    return email


def clean_name(name: str) -> str:
    name = name.strip()
    if not 1 <= len(name) <= 100 or any(ord(c) < 32 for c in name):
        raise ValueError("Enter a name (1–100 characters).")
    return name


class LoginBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    email: str = Field(max_length=254)
    password: SecretStr = Field(min_length=1, max_length=128)
    _email = field_validator("email")(clean_email)


class SignupBody(LoginBody):
    name: str = Field(min_length=1, max_length=100)
    password: SecretStr = Field(min_length=12, max_length=128)
    _name = field_validator("name")(clean_name)


class ProfileBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    _name = field_validator("name")(clean_name)


class EmailBody(BaseModel):
    email: str = Field(max_length=254)
    _email = field_validator("email")(clean_email)

class CodeBody(BaseModel):
    challenge: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    code: str = Field(pattern=r"^[0-9]{6}$")

class ResetBody(CodeBody):
    password: SecretStr = Field(min_length=12,max_length=128)

class UserOut(BaseModel):
    role: str
    id: str
    name: str
    email: str


class AuthOut(BaseModel):
    user: UserOut


class RateLimiter:
    """Small, bounded single-process rate limit; use shared limiting for deployment."""
    def __init__(self):
        self.entries = defaultdict(deque)
        self.lock = Lock()

    def check(self, key, capacity: int):
        now = time.monotonic()
        with self.lock:
            for k, values in list(self.entries.items()):
                if not values or values[-1] <= now - 60:
                    del self.entries[k]
            if key not in self.entries and len(self.entries) >= 2048:
                raise HTTPException(429, "Too many requests. Try again in a minute.")
            bucket = self.entries[key]
            while bucket and bucket[0] <= now - 60:
                bucket.popleft()
            if len(bucket) >= capacity:
                raise HTTPException(429, "Too many attempts. Try again in a minute.",
                                    headers={"Retry-After": "60"})
            bucket.append(now)


def create_app(store=None):
    app = FastAPI(title="AgriVision account service", version="1.0.0",
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.state.store = store if store is not None else MySQLStore()
    origin = os.getenv("APP_ORIGIN", "http://127.0.0.1:8001").rstrip("/")
    parsed = urlsplit(origin)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise RuntimeError("APP_ORIGIN must be an HTTP(S) origin without a path.")
    secure = parsed.scheme == "https"
    if not secure and parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise RuntimeError("Local HTTP is permitted only on localhost or 127.0.0.1.")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[parsed.hostname])
    limiter = RateLimiter()

    @app.middleware("http")
    async def headers_and_csrf(request: Request, call_next):
        # Only browser requests from the exact configured origin may mutate auth state.
        if request.url.path.startswith(COOKIE_PATH + "/") and request.method in {"POST", "PATCH", "PUT", "DELETE"}:
            if request.headers.get("origin") != origin or request.headers.get("x-agrivision-request") != "1":
                return JSONResponse({"detail": "Open AgriVision at its configured address and try again."}, status_code=403)
            if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                return JSONResponse({"detail": "Expected JSON."}, status_code=415)
            try:
                size = int(request.headers.get("content-length", "0"))
            except ValueError:
                size = 0
            if size < 1 or size > 16_384:
                return JSONResponse({"detail": "Invalid request size."}, status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        # Blob images for the scanner, inline style attributes for charts, and the original weather/model requests.
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' blob: data:; connect-src 'self' http://127.0.0.1:* http://localhost:* https:; "
            "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        if request.url.path.startswith(COOKIE_PATH) or request.url.path in {"/", "/index.html"}:
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(DatabaseUnavailable)
    async def db_error(request, exc):
        return JSONResponse({"detail": "MySQL is unavailable. Check the MySQL service, upgrade.sql and your .env configuration."}, status_code=503)

    @app.exception_handler(DuplicateEmail)
    async def duplicate_email(request, exc):
        return JSONResponse({"detail": "An account with this email already exists. Please sign in."}, status_code=409)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        # Never return the original input; it may include a password.
        return JSONResponse({"detail": "Check your name, email and password. New passwords must be 12–128 characters."}, status_code=422)

    def user_for(request: Request):
        digest = token_digest(request.cookies.get(COOKIE))
        if digest is None:
            raise HTTPException(401, "Please sign in.")
        user = app.state.store.get_session_user(digest)
        if user is None:
            raise HTTPException(401, "Your session expired. Please sign in again.")
        return user

    def client_key(request: Request):
        return request.client.host if request.client else "unknown"

    def expiry():
        return (datetime.now(timezone.utc) + timedelta(seconds=SESSION_SECONDS)).replace(tzinfo=None)

    def cookie(response: Response, token: str):
        response.set_cookie(COOKIE, token, path=COOKIE_PATH, httponly=True,
                            secure=secure, samesite="strict", max_age=SESSION_SECONDS)

    def public(user):
        return {"role":user["account_role"],"id": user["id"], "name": user["name"], "email": user["email"]}

    @app.get("/api/auth/health")
    def health():
        app.state.store.health()
        return {"status": "ok", "database": "connected"}

    challenges=Challenges()
    states=Challenges()

    def issue_code(email, purpose, payload, request):
        if not ready():
            raise HTTPException(503,"Set OTP_SECRET and SMTP credentials in .env and restart FastAPI.")
        limiter.check(("mail",client_key(request)),10)
        limiter.check(("recipient",email),2)
        key=new_token()
        code=f"{secrets.randbelow(1000000):06d}"
        challenges.put(key,{**payload,"purpose":purpose,"email":email,"mac":mac(key,code)})
        send_code(email,purpose,code)
        return {"challenge":key,"purpose":purpose}

    def derive(password):
        if not HASH_SLOTS.acquire(blocking=False):
            raise HTTPException(429,"Please try again shortly.")
        try:
            return hash_password(password)
        finally:
            HASH_SLOTS.release()

    def finish(response,request,account,verify=False,create=False):
        token=new_token()
        args=(token_digest(token),expiry(),token_digest(request.cookies.get(COOKIE)))
        if create:
            account=app.state.store.register(account["name"],account["email"],account["password_hash"],
                                             *args,google_id=account.get("google_id"))
        elif not app.state.store.open_session(account["id"],*args,account["password_hash"],verify):
            raise HTTPException(401,"Please sign in again.")
        cookie(response,token)
        return {"user":public(account)}

    @app.post("/api/auth/signup",status_code=202)
    def signup(body:SignupBody,request:Request):
        limiter.check(("signup",client_key(request)),5)
        if app.state.store.get_user_by_email(body.email):
            raise DuplicateEmail()
        return issue_code(body.email,"signup",{"name":body.name,"password_hash":derive(body.password.get_secret_value())},request)

    @app.post("/api/auth/login")
    def login(body:LoginBody,request:Request,response:Response):
        limiter.check(("login",client_key(request)),10)
        u=app.state.store.get_user_by_email(body.email)
        with HASH_SLOTS:
            valid=verify_password(body.password.get_secret_value(),u["password_hash"] if u else DUMMY_HASH)
        if not u or not valid:
            raise HTTPException(401,"Incorrect email or password.")
        if not u["verified"]:
            return issue_code(body.email,"verify",u,request)
        return finish(response,request,u)

    @app.post("/api/auth/verify",response_model=AuthOut)
    def verify(body:CodeBody,request:Request,response:Response):
        limiter.check(("verify",client_key(request)),15)
        u=challenges.take(body.challenge,body.code)
        if u["purpose"] not in ("signup","verify"):
            raise HTTPException(400,"Use the correct verification form.")
        return finish(response,request,u,verify=True,create=u["purpose"]=="signup")

    @app.post("/api/auth/forgot",status_code=202)
    def forgot(body:EmailBody,request:Request):
        limiter.check(("forgot",client_key(request)),5)
        u=app.state.store.get_user_by_email(body.email)
        # Keep public response identical for unknown and registered addresses.
        if not ready():
            raise HTTPException(503,"Email service is not configured.")
        if not u:
            limiter.check(("mail",client_key(request)),10)
            limiter.check(("recipient",body.email),2)
            return {"challenge":new_token(),"purpose":"reset"}
        return issue_code(body.email,"reset",u,request)

    @app.post("/api/auth/reset")
    def reset(body:ResetBody,request:Request,response:Response):
        limiter.check(("reset",client_key(request)),10)
        u=challenges.take(body.challenge,body.code)
        if u["purpose"]!="reset" or not app.state.store.reset(u["id"],u["password_hash"],derive(body.password.get_secret_value())):
            raise HTTPException(400,"Please request a new reset code.")
        response.delete_cookie(COOKIE,path=COOKIE_PATH,httponly=True,secure=secure,samesite="strict")
        return {"status":"changed"}

    @app.get("/api/auth/admin")
    def admin(user=Depends(user_for)):
        if user["account_role"]!="admin":
            raise HTTPException(403,"Administrator access required.")
        return {"verified_accounts":app.state.store.stats()}

    @app.post("/api/auth/google/start")
    def google_start(request:Request,response:Response,link:bool=False):
        if not google_login.enabled():
            raise HTTPException(503,"Configure Google credentials in .env first.")
        limiter.check(("google",client_key(request)),10)
        uid=user_for(request)["id"] if link else None
        state,verifier,binding=new_token(),new_token(),new_token()
        states.put(state,{"verifier":verifier,"binding":binding,"uid":uid,"session":token_digest(request.cookies.get(COOKIE)) if link else None})
        response.set_cookie("av_google",binding,httponly=True,samesite="lax",secure=secure,
                            path=COOKIE_PATH+"/google",max_age=600)
        return {"url":google_login.authorize(origin,state,verifier)}

    @app.get("/api/auth/google/callback")
    def google_callback(request:Request,state:str="",code:str=""):
        def redirect(message):
            r=RedirectResponse("/?google="+message,status_code=303)
            r.delete_cookie("av_google",path=COOKIE_PATH+"/google",secure=secure,httponly=True,samesite="lax")
            return r
        try:
            flow=states.take(state)
            if not code or not secrets.compare_digest(flow["binding"],request.cookies.get("av_google","")):
                return redirect("failed")
            info=google_login.identity(origin,code,flow["verifier"])
            email=clean_email(info["email"])
            sub=info["sub"]
            if flow["uid"]:
                active=app.state.store.get_session_user(flow["session"])
                if not active or active["id"]!=flow["uid"]:
                    return redirect("failed")
                existing=app.state.store.get_user_by_email(email)
                if not existing or existing["id"]!=flow["uid"] or not existing["verified"]:
                    return redirect("mismatch")
                if existing["google_id"]==sub or app.state.store.link_google(existing["id"],sub):
                    return redirect("linked")
                return redirect("failed")
            account=app.state.store.google_user(sub)
            if account and account["email"]!=email:
                return redirect("mismatch")
            if not account and app.state.store.get_user_by_email(email):
                return redirect("link")
            r=redirect("ok")
            if account:
                finish(r,request,account)
            else:
                # Third-party email addresses need local proof of ownership as well.
                if not email.endswith("@gmail.com") and not info.get("hd"):
                    return redirect("register")
                finish(r,request,{"google_id":sub,"email":email,"name":clean_name((info.get("name") or email)[:100]),
                                  "password_hash":derive(new_token())},create=True)
            return r
        except (HTTPException,DuplicateEmail,ValueError,TypeError):
            return redirect("failed")

    @app.get("/api/auth/me", response_model=AuthOut)
    def me(user=Depends(user_for)):
        return {"user": public(user)}

    @app.patch("/api/auth/profile", response_model=AuthOut)
    def update_profile(body: ProfileBody, user=Depends(user_for)):
        result = app.state.store.update_name(user["id"], body.name)
        if not result:
            raise HTTPException(401, "Account unavailable. Sign in again.")
        return {"user": public(result)}

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response):
        digest = token_digest(request.cookies.get(COOKIE))
        if digest is not None:
            app.state.store.revoke(digest)
        response.delete_cookie(COOKIE, path=COOKIE_PATH, httponly=True,
                               secure=secure, samesite="strict")
        return {"status": "signed_out"}

    # Explicit API routes must be registered before the catch-all static frontend.
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
    return app


app = create_app()
