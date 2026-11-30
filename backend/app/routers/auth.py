"""【负责人 A】JWT 认证:登录/注册/当前用户
要求(任务清单-按人.md §A):
- POST /api/v1/auth/login  -> {access_token, token_type, user}
- POST /api/v1/auth/register (仅 admin)
- GET  /api/v1/auth/me
- 三角色: surveyor / reviewer / admin,写 Depends(get_current_user) 和 role 校验依赖
- 密码用 passlib bcrypt;token 用 python-jose HS256,过期 12h
"""
