"""AI Red Team - 安全工具 (bcrypt + python-jose JWT)"""

import bcrypt
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError, ExpiredSignatureError
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.db.base import get_db
from backend.db.models import Users

# tokenUrl is informational (used by Swagger UI). Login accepts JSON.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def hash_password(password: str) -> str:
    """使用 bcrypt 哈希密码"""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    """验证密码（兼容非法哈希，不抛出异常）"""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(subject: str, expires_delta: Optional[timedelta] = None) -> str:
    """创建 JWT access token"""
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode = {"sub": str(subject), "iat": now, "exp": expire}
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> Dict[str, Any]:
    """解码 JWT token，返回 payload 或错误标记"""
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except ExpiredSignatureError:
        return {"expired": True}
    except JWTError:
        return {"invalid": True}


def get_current_user(
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> Users:
    """依赖注入：从 Authorization: Bearer <token> 解析当前用户"""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="未认证或凭据无效",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise unauthorized

    payload = decode_token(token)
    if payload.get("expired"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="令牌已过期",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if payload.get("invalid") or "sub" not in payload:
        raise unauthorized

    user = db.query(Users).filter(Users.id == payload["sub"]).first()
    if not user:
        raise unauthorized
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="账户已被禁用")
    return user


def get_current_active_superuser(current_user: Users = Depends(get_current_user)) -> Users:
    """依赖注入：要求当前用户为超级管理员"""
    if not current_user.is_superuser:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要超级管理员权限")
    return current_user


def is_admin_user(user: Optional[Users]) -> bool:
    """平台管理员判定：is_superuser=True 或 role=admin。

    观察用户（role=observer）只能读取；写操作在 `main.py` 的中间件里统一拦截，
    避免逐个接口遗漏。
    """
    if user is None:
        return False
    if user.is_superuser:
        return True
    return (getattr(user, "role", None) or "observer") == "admin"


def get_current_admin_user(current_user: Users = Depends(get_current_user)) -> Users:
    """依赖注入：要求平台管理员（管理员可写，观察用户只读）"""
    if not is_admin_user(current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="观察用户仅有查看权限，不能执行管理或写操作",
        )
    return current_user
