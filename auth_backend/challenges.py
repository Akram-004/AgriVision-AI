"""Short-lived challenges for a single local Uvicorn worker."""
import os, secrets, time, hmac, threading, ssl, smtplib
from email.message import EmailMessage
from fastapi import HTTPException

class Challenges:
    def __init__(self):
        self.lock = threading.Lock()
        self.items = {}

    def put(self, key, value):
        with self.lock:
            now=time.monotonic()
            self.items={k:v for k,v in self.items.items() if v[0]>now}
            if len(self.items)>=1024:
                raise HTTPException(429,"Please try again later.")
            self.items[key]=(now+600,value,5)

    def take(self,key,code=None):
        with self.lock:
            expiry,data,left=self.items.pop(key,(0,None,0))
            if expiry>time.monotonic():
                if code is None or hmac.compare_digest(data["mac"],mac(key,code)):
                    return data
                if left>1:
                    self.items[key]=(expiry,data,left-1)
        raise HTTPException(400,"Invalid or expired code. Request a new one if needed.")

def mac(key,code):
    return hmac.digest(os.environ["OTP_SECRET"].encode(),(key+":"+code).encode(),"sha256")

def ready():
    return len(os.getenv("OTP_SECRET",""))>=32 and all(os.getenv(k) for k in ("SMTP_USER","SMTP_PASSWORD","SMTP_HOST"))

def send_code(email, purpose, code):
    msg=EmailMessage()
    msg["From"]=os.getenv("SMTP_FROM") or os.environ["SMTP_USER"]
    msg["To"]=email
    msg["Subject"]="AgriVision AI · "+purpose
    msg.set_content(f"Your AgriVision code for {purpose} is {code}. It expires in 10 minutes. Keep it private. If you did not request this, ignore the email.")
    try:
        with smtplib.SMTP_SSL(os.environ["SMTP_HOST"],int(os.getenv("SMTP_PORT","465")),
                              context=ssl.create_default_context(),timeout=9) as server:
            server.login(os.environ["SMTP_USER"],os.environ["SMTP_PASSWORD"])
            server.send_message(msg)
    except (OSError,ValueError,smtplib.SMTPException):
        raise HTTPException(503,"Email could not be sent. Check SMTP settings and try again.") from None
