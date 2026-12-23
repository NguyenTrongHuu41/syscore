"""Bảo mật: TOTP (RFC 6238), mã hóa cột nhạy cảm AES-256-GCM (NFR-055), xác thực lại step-up (FR-180)."""
import os, hmac, hashlib, struct, time, base64, secrets, datetime as dt
from fastapi import Depends, Header, HTTPException
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_PREFIX = "enc:v1:"


def _key():
    k = os.getenv("ENC_KEY", "")
    return hashlib.sha256(k.encode()).digest()  # khóa 32 byte suy ra từ ENC_KEY


def enc(text):
    if text is None or text == "" or str(text).startswith(_PREFIX): return text
    nonce = secrets.token_bytes(12)
    return _PREFIX + base64.urlsafe_b64encode(nonce + AESGCM(_key()).encrypt(nonce, str(text).encode(), None)).decode()


def dec(text):
    if not text or not str(text).startswith(_PREFIX): return text
    raw = base64.urlsafe_b64decode(text[len(_PREFIX):])
    return AESGCM(_key()).decrypt(raw[:12], raw[12:], None).decode()


def dec_rows(rows, *cols):
    for r in rows:
        for c in cols:
            if c in r: r[c] = dec(r[c])
    return rows


# ---------- TOTP ----------
def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _hotp(secret, counter):
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    h = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    o = h[-1] & 15
    return f"{(struct.unpack('>I', h[o:o + 4])[0] & 0x7fffffff) % 1000000:06d}"


def totp_ok(secret, code, window=1):
    code = (code or "").strip().replace(" ", "")
    if not (code.isdigit() and len(code) == 6): return False
    t = int(time.time() // 30)
    return any(hmac.compare_digest(_hotp(secret, t + d), code) for d in range(-window, window + 1))


def otpauth_uri(secret, username, issuer="VanTaiPro"):
    return f"otpauth://totp/{issuer}:{username}?secret={secret}&issuer={issuer}&algorithm=SHA1&digits=6&period=30"


def qr_svg(uri):
    import segno, io
    b = io.BytesIO(); segno.make(uri, error="m").save(b, kind="svg", border=2, xmldecl=False, svgns=True, omitsize=True); return b.getvalue().decode()


def user_secret(conn, user_id, active=True):
    r = conn.execute("SELECT factor_id,secret_enc FROM User_Mfa_Factors WHERE user_id=%s AND factor_type='TOTP' AND is_active=%s ORDER BY factor_id DESC LIMIT 1", (user_id, active)).fetchone()
    return (r["factor_id"], dec(r["secret_enc"])) if r else (None, None)
