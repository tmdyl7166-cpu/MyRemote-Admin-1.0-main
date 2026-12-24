"""AI Red Team - 认证与权限 API 路由"""

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
    get_current_active_superuser,
)
from backend.db.base import get_db
from backend.db.models import Users, Roles, UserRoles

router = APIRouter(prefix="/auth", tags=["auth"])


# --- Pydantic 模型 ---

class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=150)
    password: str = Field(..., min_length=1)
    remember_me: bool = False


class UserResponse(BaseModel):
    id: str
    username: str
    email: str
    is_superuser: bool
    is_active: bool
    role: str = "observer"
    display_name: Optional[str] = None
    permissions: List[str] = []
    roles: List[str] = []


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=150)
    email: str = Field(..., min_length=3, max_length=191)
    password: str = Field(..., min_length=6)
    role_names: List[str] = []


def _role_names(user: Users) -> List[str]:
    return [ur.role.name for ur in user.roles if ur.role is not None]


def _effective_role(user: Users) -> str:
    if user.is_superuser or getattr(user, "role", None) == "admin":
        return "admin"
    role = getattr(user, "role", None)
    return role if role in ("observer", "operator") else "observer"


def _user_to_dict(user: Users) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "is_superuser": user.is_superuser,
        "is_active": user.is_active,
        "role": _effective_role(user),
        "display_name": getattr(user, "display_name", None),
        "permissions": list(getattr(user, "permissions", None) or []),
        "roles": _role_names(user),
    }


# --- 端点 ---

@router.post("/login")
async def login(request: LoginRequest, db: Session = Depends(get_db)):
    """用户登录：校验用户名/密码，返回 JWT access token"""
    user = db.query(Users).filter(Users.username == request.username).first()

    if not user or not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="账户已被禁用",
        )

    access_token = create_access_token(subject=user.id)

    user.last_login = datetime.now(timezone.utc)
    db.add(user)
    db.commit()

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": _user_to_dict(user),
    }


@router.get("/me", response_model=UserResponse)
async def read_current_user(current_user: Users = Depends(get_current_user)):
    """获取当前登录用户身份与角色（需要有效 Bearer token）"""
    return _user_to_dict(current_user)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: RegisterRequest,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_active_superuser),
):
    """注册新用户 —— 仅超级管理员可调用（避免开放注册）"""
    existing = db.query(Users).filter(
        (Users.username == request.username) | (Users.email == request.email)
    ).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="用户名或邮箱已存在")

    user = Users(
        username=request.username,
        email=request.email,
        password_hash=hash_password(request.password),
        is_superuser=False,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    for role_name in request.role_names:
        role = db.query(Roles).filter(Roles.name == role_name).first()
        if not role:
            role = Roles(name=role_name, description=f"auto-created role: {role_name}")
            db.add(role)
            db.commit()
            db.refresh(role)
        db.add(UserRoles(user_id=user.id, role_id=role.id))
    db.commit()
    db.refresh(user)

    return _user_to_dict(user)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6)


@router.post("/change-password")
async def change_password(
    request: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
):
    """修改当前用户密码（首次登录后应立即调用）"""
    if not verify_password(request.current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="当前密码不正确")
    if request.new_password == request.current_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="新密码不能与当前密码相同")
    current_user.password_hash = hash_password(request.new_password)
    db.add(current_user)
    db.commit()
    return {"status": "ok", "message": "密码已更新，请重新登录"}
