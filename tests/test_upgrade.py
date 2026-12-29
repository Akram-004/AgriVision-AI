"""Run from project root. Uses SQLite for test data and mocks both external services."""
import unittest,sqlite3,os
from unittest.mock import patch
from contextlib import contextmanager
from urllib.parse import parse_qs,urlsplit
from fastapi.testclient import TestClient
from auth_backend import main
from auth_backend.db import MySQLStore
from auth_backend.security import hash_password

class TestStore(MySQLStore):
    def __init__(self):
        self.con=sqlite3.connect(":memory:",check_same_thread=False)
        self.con.row_factory=lambda c,r:dict(zip([d[0] for d in c.description],r))
        self.con.executescript("""
        CREATE TABLE users(id TEXT PRIMARY KEY,name TEXT,email TEXT UNIQUE,password_hash TEXT);
        CREATE TABLE account_access(user_id TEXT PRIMARY KEY,verified INTEGER,account_role TEXT DEFAULT 'farmer', google_id TEXT UNIQUE);
        CREATE TABLE sessions(token_hash BLOB PRIMARY KEY,user_id TEXT,expires_at TEXT);
        """)
    @contextmanager
    def transaction(self):
        with self.con:
            yield self
    def execute(self,q,params=()):
        self.cursor=self.con.execute(q.replace(" FOR UPDATE","").replace("%s","?").replace("UTC_TIMESTAMP(6)","CURRENT_TIMESTAMP"),params)
        self.rowcount=self.cursor.rowcount
    def fetchone(self):return self.cursor.fetchone()
    def fetchall(self):return self.cursor.fetchall()

base="http://127.0.0.1:8001"
headers={"Origin":base,"X-AgriVision-Request":"1"}
login={"email":"field@gmail.com","password":"a-long-password-for-tests"}
class TestAuth(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{"APP_ORIGIN":base,"OTP_SECRET":"x"*40,"SMTP_USER":"test","SMTP_PASSWORD":"fake","SMTP_HOST":"test","GOOGLE_CLIENT_ID":"id","GOOGLE_CLIENT_SECRET":"secret"})
        env.start();self.addCleanup(env.stop)
        self.store=TestStore()
        self.client=TestClient(main.create_app(self.store),base_url=base)
        self.addCleanup(self.store.con.close)
        mail=patch.object(main,"send_code")
        self.mail=mail.start();self.addCleanup(mail.stop)
    def post(self,path,data={}):
        return self.client.post("/api/auth/"+path,json=data,headers=headers)
    def otp(self,res):
        return {"challenge":res.json()["challenge"],"code":self.mail.call_args.args[2]}
    def signup(self):
        r=self.post("signup",{**login,"name":"Field"})
        self.assertEqual(r.status_code,202)
        self.assertEqual(self.client.get("/api/auth/me").status_code,401)
        otp=self.otp(r)
        wrong="000001" if otp["code"]!="000001" else "000002"
        self.assertEqual(self.post("verify",{**otp,"code":wrong}).status_code,400)
        self.assertEqual(self.post("verify",otp).json()["user"]["role"],"farmer")
        self.assertEqual(self.post("verify",otp).status_code,400)
    def test_roles(self):
        self.signup()
        self.assertEqual(self.client.get("/api/auth/admin").status_code,403)
        self.store.con.execute("UPDATE account_access SET account_role='admin'")
        self.assertEqual(self.client.get("/api/auth/admin").json()["verified_accounts"]["admin"],1)
        self.assertEqual(self.post("signup",{**login,"name":"a","role":"admin"}).status_code,422)
    def test_reset(self):
        self.signup()
        before=self.client.cookies.get(main.COOKIE)
        payload={**self.otp(self.post("forgot",{"email":login["email"]})),"password":"a-new-test-password"}
        self.assertEqual(self.post("reset",payload).status_code,200)
        self.assertEqual(self.post("reset",payload).status_code,400)
        self.assertIsNone(self.store.get_session_user(main.token_digest(before)))
        self.assertEqual(self.post("login",login).status_code,401)
        self.assertEqual(self.post("login",{**login,"password":payload["password"]}).status_code,200)
    def test_existing(self):
        self.store.con.execute("INSERT INTO users VALUES('1','Field',?,?)",(login["email"],hash_password(login["password"])))
        self.store.con.execute("INSERT INTO account_access(user_id,verified) VALUES('1',0)")
        self.assertEqual(self.post("verify",self.otp(self.post("login",login))).status_code,200)
        self.post("logout")
        self.assertIn("user",self.post("login",login).json())
    def google(self,link=False):
        start=self.post("google/start"+("?link=true" if link else ""))
        state=parse_qs(urlsplit(start.json()["url"]).query)["state"][0]
        with patch.object(main.google_login,"identity",return_value={"email":login["email"],"sub":"abc","name":"Field"}):
            r=self.client.get("/api/auth/google/callback?state="+state+"&code=sample",follow_redirects=False)
            self.assertEqual(self.client.get("/api/auth/google/callback?state="+state+"&code=sample",follow_redirects=False).headers["location"],"/?google=failed")
            return r.headers["location"]
    def test_google(self):
        self.assertEqual(self.google(),"/?google=ok")
        self.assertEqual(self.client.get("/api/auth/me").status_code,200)
        self.post("logout")
        self.assertEqual(self.google(),"/?google=ok")
    def test_link(self):
        self.signup()
        self.assertEqual(self.google(),"/?google=link")
        self.assertEqual(self.google(True),"/?google=linked")
        self.post("logout")
        self.assertEqual(self.google(),"/?google=ok")
    def test_no_bypass(self):
        self.assertEqual(self.client.post("/api/auth/login",json=login).status_code,403)
        self.assertEqual(self.post("google/start?link=true").status_code,401)
        self.assertEqual(self.client.get("/api/auth/admin").status_code,401)
