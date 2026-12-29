"""MySQL data access; every SQL value uses parameter binding."""
from contextlib import contextmanager
from datetime import datetime
import logging
import os
from pathlib import Path
from uuid import uuid4
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env", interpolate=False)
log = logging.getLogger(__name__)


class DatabaseUnavailable(Exception):
    """DB not installed, not running, configuration invalid, or schema missing."""


class DuplicateEmail(Exception):
    """Unique email constraint prevented registration."""


class MySQLStore:
    @contextmanager
    def transaction(self):
        try:
            import mysql.connector
            from mysql.connector import Error
        except ImportError as exc:
            raise DatabaseUnavailable("Install requirements-auth.txt.") from exc

        password = os.getenv("DB_PASSWORD")
        if not password or password == "CHANGE_ME":
            raise DatabaseUnavailable("Set DB_PASSWORD in .env.")
        conn = cursor = None
        try:
            conn = mysql.connector.connect(
                host=os.getenv("DB_HOST", "127.0.0.1"),
                port=int(os.getenv("DB_PORT", "3306")),
                user=os.getenv("DB_USER", "agrivision_app"),
                password=password,
                database=os.getenv("DB_NAME", "agrivision_auth"),
                charset="utf8mb4", autocommit=False,
                connection_timeout=5,
            )
            cursor = conn.cursor(dictionary=True, buffered=True)
            yield cursor
            conn.commit()
        except Error as exc:
            if conn is not None:
                try:
                    conn.rollback()
                except Error:
                    pass
            if exc.errno == 1062:
                raise DuplicateEmail() from exc
            # Do not put connection details, passwords or SQL values in HTTP errors.
            log.warning("MySQL operation failed; errno=%s", exc.errno)
            raise DatabaseUnavailable() from exc
        except (ValueError, TypeError) as exc:
            raise DatabaseUnavailable() from exc
        finally:
            if cursor is not None:
                try:
                    cursor.close()
                except Error:
                    pass
            if conn is not None:
                try:
                    conn.close()
                except Error:
                    pass

    def health(self):
        with self.transaction() as c:
            c.execute("SELECT id FROM users LIMIT 1")
            c.fetchone()
            c.execute("SELECT account_role, google_id, verified FROM account_access LIMIT 1")
            c.fetchone()
            c.execute("SELECT token_hash FROM sessions LIMIT 1")
            c.fetchone()

    @staticmethod
    def _issue(c, user_id: str, token_hash: bytes, expires: datetime, old_hash: bytes | None):
        c.execute("DELETE FROM sessions WHERE expires_at <= UTC_TIMESTAMP(6)")
        if old_hash is not None:
            c.execute("DELETE FROM sessions WHERE token_hash = %s", (old_hash,))
        c.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, %s)",
            (token_hash, user_id, expires),
        )

    def register(self, name: str, email: str, password_hash: str,
                 digest: bytes, expires: datetime, old_hash: bytes | None, google_id=None):
        user_id = str(uuid4())
        with self.transaction() as c:
            c.execute(
                "INSERT INTO users (id, name, email, password_hash) VALUES (%s, %s, %s, %s)",
                (user_id, name, email, password_hash),
            )
            c.execute("INSERT INTO account_access(user_id,verified,google_id) VALUES (%s,1,%s)", (user_id,google_id))
            self._issue(c, user_id, digest, expires, old_hash)
        return {"id": user_id, "name": name, "email": email, "account_role": "farmer"}

    def get_user_by_email(self, email: str):
        with self.transaction() as c:
            c.execute("SELECT u.*,a.verified,a.account_role,a.google_id FROM users u JOIN account_access a ON u.id=a.user_id WHERE u.email = %s", (email,))
            return c.fetchone()

    def open_session(self, user_id, digest, expires, old_hash, expected_hash, verify=False):
        with self.transaction() as c:
            c.execute("SELECT password_hash FROM users WHERE id=%s FOR UPDATE",(user_id,))
            row=c.fetchone()
            if not row or row["password_hash"]!=expected_hash:
                return False
            if verify:
                c.execute("UPDATE account_access SET verified=1 WHERE user_id=%s",(user_id,))
            self._issue(c, user_id, digest, expires, old_hash)

        return True

    def get_session_user(self, digest: bytes):
        with self.transaction() as c:
            c.execute(
                """SELECT u.id, u.name, u.email, a.account_role
                   FROM sessions AS s INNER JOIN users AS u ON s.user_id = u.id
                   JOIN account_access a ON a.user_id=u.id AND a.verified=1
                   WHERE s.token_hash = %s AND s.expires_at > UTC_TIMESTAMP(6)""",
                (digest,),
            )
            return c.fetchone()

    def update_name(self, user_id: str, name: str):
        with self.transaction() as c:
            c.execute("UPDATE users SET name = %s WHERE id = %s", (name, user_id))
            c.execute("SELECT u.id,u.name,u.email,a.account_role FROM users u JOIN account_access a ON a.user_id=u.id WHERE u.id = %s", (user_id,))
            return c.fetchone()

    def revoke(self, digest: bytes):
        with self.transaction() as c:
            c.execute("DELETE FROM sessions WHERE token_hash = %s", (digest,))

    def reset(self, uid, old, new):
        with self.transaction() as c:
            c.execute("SELECT password_hash FROM users WHERE id=%s FOR UPDATE",(uid,))
            row=c.fetchone()
            if not row or row["password_hash"]!=old:
                return False
            c.execute("UPDATE users SET password_hash=%s WHERE id=%s",(new,uid))
            c.execute("UPDATE account_access SET verified=1 WHERE user_id=%s",(uid,))
            c.execute("DELETE FROM sessions WHERE user_id=%s",(uid,))
        return True

    def google_user(self, sub):
        with self.transaction() as c:
            c.execute("SELECT u.*,a.account_role FROM users u JOIN account_access a ON u.id=a.user_id WHERE a.google_id=%s AND a.verified=1",(sub,))
            return c.fetchone()

    def link_google(self, uid, sub):
        with self.transaction() as c:
            c.execute("UPDATE account_access SET google_id=%s WHERE user_id=%s AND verified=1 AND google_id IS NULL",(sub,uid))
            return c.rowcount==1

    def stats(self):
        with self.transaction() as c:
            c.execute("SELECT account_role, COUNT(*) AS total FROM account_access WHERE verified=1 GROUP BY account_role")
            return {x["account_role"]:x["total"] for x in c.fetchall()}
