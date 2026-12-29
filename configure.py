"""Run in the VS Code terminal after copying your existing .env."""
from pathlib import Path
from getpass import getpass
import secrets
from dotenv import dotenv_values,set_key
from auth_backend.main import clean_email

path=Path(__file__).resolve().with_name(".env")
if not path.exists():
    raise SystemExit("Copy .env.example to .env and fill in your MySQL settings first.")
data=dotenv_values(path,interpolate=False)
if not data.get("DB_PASSWORD") or data["DB_PASSWORD"]=="CHANGE_ME":
    raise SystemExit("Copy your working database settings to .env first.")
def save(k,v):
    if any(c in v for c in "\r\n"):
        raise SystemExit("Please enter one line per setting.")
    set_key(str(path),k,v,quote_mode="always")
if len(data.get("OTP_SECRET") or "")<32:
    save("OTP_SECRET",secrets.token_urlsafe(48))
print("Existing database settings preserved. Press Enter to skip an already configured service.")
sender=input("Gmail sender address for verification messages > ").strip()
if sender:
    sender=clean_email(sender)
    password=getpass("Gmail app password (input hidden) > ").replace(" ","")
    if not password:raise SystemExit("App password missing. Run setup again.")
    for k,v in dict(SMTP_HOST="smtp.gmail.com",SMTP_PORT="465",SMTP_USER=sender,SMTP_FROM=sender,SMTP_PASSWORD=password).items():
        save(k,v)
print("Configuration saved.")
