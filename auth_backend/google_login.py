"""Google authorization code flow with PKCE and Google's HTTPS UserInfo endpoint."""
import os, base64, hashlib
from urllib.parse import urlencode
import httpx
from fastapi import HTTPException

def enabled():
    return bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET"))

def authorize(origin,state,verifier):
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return "https://accounts.google.com/o/oauth2/v2/auth?"+urlencode({
        "client_id":os.environ["GOOGLE_CLIENT_ID"],"redirect_uri":origin+"/api/auth/google/callback",
        "scope":"openid email profile","response_type":"code","state":state,
        "code_challenge":challenge,"code_challenge_method":"S256","prompt":"select_account"})

def identity(origin,code,verifier):
    try:
        response=httpx.post("https://oauth2.googleapis.com/token",data={
            "client_id":os.environ["GOOGLE_CLIENT_ID"],"client_secret":os.environ["GOOGLE_CLIENT_SECRET"],
            "code":code,"code_verifier":verifier,"grant_type":"authorization_code",
            "redirect_uri":origin+"/api/auth/google/callback"},timeout=10)
        response.raise_for_status()
        token=response.json()["access_token"]
        info=httpx.get("https://openidconnect.googleapis.com/v1/userinfo",
                       headers={"Authorization":"Bearer "+token},timeout=10)
        info.raise_for_status()
        data=info.json()
        if data.get("email_verified") is not True or not data.get("sub") or not data.get("email"):
            raise ValueError()
        return data
    except (httpx.HTTPError,ValueError,KeyError,TypeError):
        raise HTTPException(400,"Google verification failed.") from None
