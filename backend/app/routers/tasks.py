"""【负责人 A】任务 CRUD (F1) + 影像上传 (F2) + 推理触发 (F3)——签名已定,只填 TODO。
状态机: pending->uploading->inferring->reviewing->done / failed,非法流转 409。
"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_session
from app.schemas import ImageOut, InferAccepted, InferStart, PageOut, TaskCreate, TaskOut, TaskPatch

router = APIRouter(prefix="/tasks", tags=["tasks"])

# 任务状态机(非法流转一律 409,前端按钮按此置灰)
VALID_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"uploading"},
    "uploading": {"inferring", "failed"},
    "inferring": {"reviewing", "failed", "uploading"},   # uploading = 用户取消推理,可重新触发
    "reviewing": {"done"},
    "failed": {"uploading"},
    "done": set(),
}


def _check_transition(cur: str, nxt: str) -> None:
    if nxt not in VALID_TRANSITIONS.get(cur, set()):
        raise HTTPException(409, f"非法状态流转: {cur} -> {nxt}")


@router.post("", response_model=TaskOut, status_code=201)
async def create_task(body: TaskCreate, session: AsyncSession = Depends(get_session)) -> TaskOut:
    """TODO(A): 同名任务 409;owner = 当前用户(套 auth.get_current_user 依赖)。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.get("", response_model=PageOut)
async def list_tasks(page: int = 1, size: int = 20, status_filter: str | None = None,
                     keyword: str | None = None,
                     session: AsyncSession = Depends(get_session)) -> PageOut:
    """TODO(A): 分页 + status/keyword 过滤。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: str, session: AsyncSession = Depends(get_session)) -> TaskOut:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.patch("/{task_id}", response_model=TaskOut)
async def patch_task(task_id: str, body: TaskPatch,
                     session: AsyncSession = Depends(get_session)) -> TaskOut:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.delete("/{task_id}", status_code=204)
async def delete_task(task_id: str, session: AsyncSession = Depends(get_session)) -> None:
    """TODO(A): 级联删除(库表已 ON DELETE CASCADE,直接删 task 行)。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


# ---------- 影像 (F2) ----------
@router.post("/{task_id}/images", response_model=list[ImageOut], status_code=201)
async def upload_images(task_id: str, files: list[UploadFile],
                        session: AsyncSession = Depends(get_session)) -> list[ImageOut]:
    """TODO(A): rasterio 校验 GeoTIFF + 仿射变换(无 CRS -> 400);
    写盘 + 写 images 行;任务状态 pending->uploading(_check_transition)。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.get("/{task_id}/images", response_model=list[ImageOut])
async def list_images(task_id: str, session: AsyncSession = Depends(get_session)) -> list[ImageOut]:
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


# ---------- 推理 (F3, 异步) ----------
@router.post("/{task_id}/infer", response_model=InferAccepted, status_code=202)
async def start_infer(task_id: str, body: InferStart,
                      session: AsyncSession = Depends(get_session)) -> InferAccepted:
    """TODO(A): 状态须为 uploading -> _check_transition;
    写 inferences 行(pending) -> celery 派发 run_inference.delay() -> 状态 inferring。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.get("/{task_id}/progress")
async def get_progress(task_id: str, session: AsyncSession = Depends(get_session)) -> dict:
    """TODO(A): 读 inferences 表 -> ProgressOut 结构(见 00-handoff-formats.md §3b)。
    WebSocket /ws/tasks/{id}/progress 推送同构 payload,断线靠轮询兜底。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")


@router.post("/{task_id}/cancel", status_code=200)
async def cancel_infer(task_id: str, session: AsyncSession = Depends(get_session)) -> dict:
    """TODO(A): celery revoke + inferences.status='cancelled';
    任务状态 inferring -> uploading(_check_transition 已放行),用户可重新触发推理。
    前端收到 200 后按钮复位;inference 的 cancelled 只记录在 inferences 表。"""
    raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, "TODO by A")
