import secrets

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings


def require_admin(credentials: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False))):
    if not settings.admin_token:
        raise HTTPException(503, "请先在服务端设置 ADMIN_TOKEN 并重启服务")
    if not credentials or not secrets.compare_digest(
        credentials.credentials.encode(), settings.admin_token.encode()
    ):
        raise HTTPException(401, "工作台密钥无效", headers={"WWW-Authenticate": "Bearer"})
