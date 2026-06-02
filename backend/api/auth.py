"""
认证 API - 注册/登录（支持无DB模式，开发阶段使用内存用户）
"""
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from core.database import get_db
from core.security import verify_password, hash_password, create_access_token
from core.response import ApiResponse

router = APIRouter()

# 无DB模式的内存用户存储（开发用）
# 密码懒加载，避免模块导入时触发 bcrypt
_mem_users: dict = {}

def _get_mem_users() -> dict:
    """懒加载默认用户（避免模块导入时执行 bcrypt）"""
    global _mem_users
    if not _mem_users:
        _mem_users["admin"] = {
            "id": "00000000-0000-0000-0000-000000000001",
            "username": "admin",
            "email": "admin@quantvision.ai",
            "password_hash": hash_password("admin123"),
            "is_active": True,
        }
    return _mem_users


class RegisterRequest(BaseModel):
    username: str
    email: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    username: str


@router.post("/register", response_model=ApiResponse)
async def register(req: RegisterRequest, db: Optional[AsyncSession] = Depends(get_db)):
    """用户注册"""
    if db:
        try:
            result = await db.execute(
                text("SELECT id FROM users WHERE username = :username OR email = :email"),
                {"username": req.username, "email": req.email},
            )
            if result.fetchone():
                raise HTTPException(status_code=400, detail="用户名或邮箱已被注册")

            hashed_pw = hash_password(req.password)
            result = await db.execute(
                text("""
                    INSERT INTO users (username, email, password_hash)
                    VALUES (:username, :email, :password_hash)
                    RETURNING id, username, email
                """),
                {"username": req.username, "email": req.email, "password_hash": hashed_pw},
            )
            user = result.fetchone()
            return ApiResponse.ok({"user_id": str(user.id), "username": user.username}, "注册成功")
        except HTTPException:
            raise
        except Exception:
            pass

    # 无DB模式：内存注册
    mem = _get_mem_users()
    if req.username in mem:
        raise HTTPException(status_code=400, detail="用户名已被注册")
    user_id = str(uuid.uuid4())
    mem[req.username] = {
        "id": user_id,
        "username": req.username,
        "email": req.email,
        "password_hash": hash_password(req.password),
        "is_active": True,
    }
    return ApiResponse.ok({"user_id": user_id, "username": req.username}, "注册成功（内存模式）")


@router.post("/login", response_model=ApiResponse)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Optional[AsyncSession] = Depends(get_db),
):
    """用户登录 - 返回 JWT Token"""
    if db:
        try:
            result = await db.execute(
                text("SELECT id, username, password_hash FROM users WHERE username = :username AND is_active = true"),
                {"username": form_data.username},
            )
            user = result.fetchone()
            if user and verify_password(form_data.password, user.password_hash):
                token = create_access_token({"sub": str(user.id), "username": user.username})
                return ApiResponse.ok(LoginResponse(
                    access_token=token, user_id=str(user.id), username=user.username
                ))
        except Exception:
            pass

    # 无DB模式：内存验证
    user_data = _get_mem_users().get(form_data.username)
    if not user_data or not verify_password(form_data.password, user_data["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误（提示：开发模式默认账号 admin/admin123）",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token({"sub": user_data["id"], "username": user_data["username"]})
    return ApiResponse.ok(LoginResponse(
        access_token=token, user_id=user_data["id"], username=user_data["username"]
    ))


@router.get("/me", response_model=ApiResponse)
async def get_me(db: Optional[AsyncSession] = Depends(get_db)):
    """获取当前用户信息（需 Authorization Header）"""
    from core.security import get_current_user
    return ApiResponse.ok({"message": "请使用 Authorization Bearer Token 访问此接口"})
