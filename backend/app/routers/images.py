"""影像（契约 12–15）。"""
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, Query, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.db.models import User
from app.deps import get_current_user, get_db
from app.errors import AppError, not_found
from app.schemas import ImageList, UploadResult
from app.security import decode_token
from app.services import image_service, task_service

router = APIRouter(tags=["images"])


@router.post(
    "/tasks/{task_id}/images",
    response_model=UploadResult,
    status_code=201,
    summary="上传影像（逐文件部分成功）",
)
def upload_images(
    task_id: UUID,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_owner_action(db, task_id, user, lock=True)
    image_service.ensure_can_upload(task)
    result = image_service.upload_images(db, task, files, user)
    db.commit()
    return result


@router.get("/tasks/{task_id}/images", response_model=ImageList, summary="影像列表")
def list_images(
    task_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = task_service.get_task_for_view(db, task_id, user)
    return ImageList(items=[image_service.to_image_out(i) for i in image_service.list_images(db, task)])


@router.delete("/images/{image_id}", status_code=204, summary="删除影像")
def delete_image(
    image_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    image = image_service.get_image(db, image_id)
    task = task_service.get_task_for_owner_action(db, image.task_id, user, lock=True)
    image_service.ensure_can_upload(task)
    image_service.delete_image(db, image, task)
    db.commit()
    return Response(status_code=204)


@router.get("/images/{image_id}/preview", summary="影像预览（PNG）")
def preview(
    image_id: UUID,
    token: str | None = Query(None, description="给 <img> 标签用的 access token"),
    authorization: str | None = Header(None),
    db: Session = Depends(get_db),
):
    # <img src> 带不了 Authorization 头，所以同时接受 ?token=
    _require_user(db, token, authorization)
    image = image_service.get_image(db, image_id)
    if not image.preview_path or not Path(image.preview_path).exists():
        raise not_found("预览图")
    return FileResponse(image.preview_path, media_type="image/png")


def _require_user(db: Session, token: str | None, authorization: str | None):
    from app.db.models import User as UserModel
    from app.errors import AppError

    raw = token
    if not raw and authorization and authorization.lower().startswith("bearer "):
        raw = authorization[7:]
    if not raw:
        raise AppError(401, "AUTH_TOKEN_INVALID", "缺少认证信息")
    payload = decode_token(raw, expected_type="access")
    user = db.get(UserModel, UUID(str(payload["sub"])))
    if user is None or not user.is_active:
        raise AppError(401, "AUTH_TOKEN_INVALID", "令牌无效或已过期")
    return user
