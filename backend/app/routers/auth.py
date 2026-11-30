"""【负责人 A】JWT 认证路由——签名已定,只填函数体(标 TODO 处)。
验收: 登录拿 token -> /auth/me 能取回当前用户(401/403 正确)。
测试账号: 迁移已 seed 管理员 admin/admin123(0001_initial.py 尾部),用它验证登录链路。
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_session
from app.schemas import LoginIn, RegisterIn, TokenOut, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


async def get_current_user(token: str, session: AsyncSession) -> UserOut:
    """全组共用的登录态依赖:解析 JWT -> 查库 -> UserOut。
    TODO(A): 实现;失败抛 401。其他路由通过 Depends 引用本函数。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


def require_role(*roles: str):
    """角色校验依赖工厂。用法: Depends(require_role('admin'))。
    TODO(A): 实现;不满足抛 403。"""
    ...


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, session: AsyncSession = Depends(get_session)) -> TokenOut:
    """TODO(A): bcrypt 校验 -> 签发 HS256 token(12h)。用户不存在/密码错统一 401。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.post("/register", response_model=UserOut, status_code=201)
async def register(body: RegisterIn, session: AsyncSession = Depends(get_session),
                   me: UserOut = Depends(get_current_user)) -> UserOut:
    """TODO(A): 仅 admin 可调(套 require_role('admin'));同名 409。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.get("/me", response_model=UserOut)
async def me(user: UserOut = Depends(get_current_user)) -> UserOut:
    return user
