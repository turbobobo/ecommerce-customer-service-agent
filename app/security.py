"""密码哈希与服务端令牌。原始令牌只交给登录用户，数据库保存摘要。"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select
from .database import SessionLocal, User, LoginToken

bearer = HTTPBearer(auto_error=False)
def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600000).hex()
    return salt + ":" + digest

def verify_password(password, stored):
    return hmac.compare_digest(password_hash(password, stored.split(":")[0]), stored)

def issue_token(db, user_id):
    raw = secrets.token_urlsafe(32)
    db.add(LoginToken(digest=hashlib.sha256(raw.encode()).hexdigest(), user_id=user_id,
                      expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=12)))
    return raw

def current_user(auth: HTTPAuthorizationCredentials = Depends(bearer)):
    if not auth:
        raise HTTPException(401, "请先登录")
    with SessionLocal() as db:
        token = db.get(LoginToken, hashlib.sha256(auth.credentials.encode()).hexdigest())
        if not token or token.expires_at < datetime.now(timezone.utc).replace(tzinfo=None):
            raise HTTPException(401, "登录已过期，请重新登录")
        user = db.get(User, token.user_id)
        if not user:
            raise HTTPException(401, "账号不存在")
        return user
