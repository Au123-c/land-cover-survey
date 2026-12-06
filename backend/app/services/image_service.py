"""影像上传、元数据、预览（契约 12–15）。

要点：
- 逐文件处理，允许部分成功；单文件失败不拖垮整批
- 1MB 分块流式写盘，超过 200MB 立即删除并记 IMAGE_TOO_LARGE
- patches_count = ceil(W/1024) * ceil(H/1024)，与推理切片规则一致
- 预览图重投影到 EPSG:3857（否则 Leaflet ImageOverlay 对不齐），最长边 ≤2048
"""
import math
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.warp import Resampling, transform_bounds
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Image, Task
from app.errors import (
    AppError,
    image_limit_exceeded,
    image_too_large,
    not_found,
    validation_error,
)
from app.schemas import ImageOut, UploadFailure, UploadResult
from app.task_state import transition

PATCH_SIZE = 1024
ALLOWED_SUFFIXES = {".tif", ".tiff"}


# ---------------------------------------------------------------- 元数据


def _epsg_of(crs: rasterio.crs.CRS) -> str:
    epsg = crs.to_epsg()
    return f"EPSG:{epsg}" if epsg else crs.to_wkt()[:60]


def read_geotiff_meta(path: str | Path) -> dict:
    """读 GeoTIFF 元数据；读不了 → IMAGE_FORMAT_INVALID，没有 CRS → IMAGE_NO_CRS。"""
    try:
        with rasterio.open(path) as ds:
            if ds.crs is None:
                raise AppError(400, "IMAGE_NO_CRS", "影像缺少坐标系")
            width, height = ds.width, ds.height
            left, bottom, right, top = ds.bounds
            west, south, east, north = transform_bounds(
                ds.crs, "EPSG:4326", left, bottom, right, top, densify_pts=21
            )
            resolution = abs(ds.transform.a) or None
            captured_at = None
            raw_dt = (ds.tags() or {}).get("TIFFTAG_DATETIME")
            if raw_dt:
                for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
                    try:
                        captured_at = datetime.strptime(raw_dt.strip(), fmt).replace(
                            tzinfo=timezone.utc
                        )
                        break
                    except ValueError:
                        continue
            return {
                "width": width,
                "height": height,
                "crs": _epsg_of(ds.crs),
                "resolution_m": float(resolution) if resolution else None,
                "bbox": [float(west), float(south), float(east), float(north)],
                "patches_count": max(1, math.ceil(width / PATCH_SIZE))
                * max(1, math.ceil(height / PATCH_SIZE)),
                "captured_at": captured_at,
            }
    except AppError:
        raise
    except Exception:
        raise AppError(400, "IMAGE_FORMAT_INVALID", "无法按 GeoTIFF 读取该文件")


# ---------------------------------------------------------------- 预览图


def _stretch(arr: np.ndarray) -> np.ndarray:
    """2%–98% 线性拉伸到 0..255。"""
    finite = arr[np.isfinite(arr)]
    if finite.size == 0:
        return np.zeros(arr.shape, dtype=np.uint8)
    lo, hi = np.percentile(finite, 2), np.percentile(finite, 98)
    if hi <= lo:
        hi = lo + 1e-6
    return (np.clip((arr - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8)


def make_preview(src_path: str | Path, out_path: str | Path, max_side: int = 2048) -> str:
    """生成带透明通道的 PNG 预览（EPSG:3857，最长边 ≤2048），返回输出路径。"""
    from PIL import Image as PILImage
    from rasterio.vrt import WarpedVRT

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with rasterio.open(src_path) as src:
        with WarpedVRT(src, crs="EPSG:3857", resampling=Resampling.bilinear) as vrt:
            scale = min(1.0, max_side / max(vrt.width, vrt.height))
            out_w = max(1, int(vrt.width * scale))
            out_h = max(1, int(vrt.height * scale))
            data = vrt.read(out_shape=(vrt.count, out_h, out_w), masked=True)
            band_count = vrt.count

    arr = data.astype("float32")
    mask = np.ma.getmaskarray(data)
    if band_count >= 3:
        rgb = np.stack([_stretch(arr[i]) for i in range(3)], axis=-1)
        valid = ~mask[:3].any(axis=0)
    else:
        band = _stretch(arr[0])
        rgb = np.stack([band, band, band], axis=-1)
        valid = ~mask[0]

    alpha = np.where(valid, 255, 0).astype(np.uint8)
    rgba = np.concatenate([rgb, alpha[..., None]], axis=-1)
    PILImage.fromarray(rgba, mode="RGBA").save(out_path, format="PNG", optimize=True)
    return str(out_path)


# ---------------------------------------------------------------- 上传


def _suffix_ok(filename: str) -> bool:
    return Path(filename).suffix.lower() in ALLOWED_SUFFIXES


def _save_stream(file_obj, dest: Path, limit_bytes: int) -> int:
    """1MB 分块写盘，超限抛 IMAGE_TOO_LARGE 并删掉半成品。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    try:
        with dest.open("wb") as fh:
            while True:
                chunk = file_obj.read(settings.UPLOAD_CHUNK)
                if not chunk:
                    break
                size += len(chunk)
                if size > limit_bytes:
                    raise image_too_large(settings.MAX_UPLOAD_MB)
                fh.write(chunk)
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    return size


def _preview_url(image_id: UUID) -> str:
    return f"{settings.API_PREFIX}/images/{image_id}/preview"


def to_image_out(image: Image) -> ImageOut:
    # bbox 可能是 WKBElement / 十六进制 EWKB 字符串，交给 ImageOut 的 before-validator 归一化
    return ImageOut(
        id=image.id,
        task_id=image.task_id,
        filename=image.filename,
        size_bytes=image.size_bytes,
        width=image.width,
        height=image.height,
        crs=image.crs,
        resolution_m=image.resolution_m,
        bbox=image.bbox,
        patches_count=image.patches_count,
        captured_at=image.captured_at,
        preview_url=_preview_url(image.id),
        created_at=image.created_at,
    )


def upload_images(db: Session, task: Task, files: list, user) -> UploadResult:
    existing = db.execute(
        select(func.count()).select_from(Image).where(Image.task_id == task.id)
    ).scalar_one()
    if existing >= settings.MAX_IMAGES_PER_TASK:
        raise image_limit_exceeded(settings.MAX_IMAGES_PER_TASK)

    uploaded: list[ImageOut] = []
    failed: list[UploadFailure] = []
    limit_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    task_dir = Path(settings.UPLOAD_DIR) / str(task.id)

    for upload in files:
        filename = Path(upload.filename or "unnamed").name
        if not _suffix_ok(filename):
            failed.append(
                UploadFailure(
                    filename=filename,
                    code="IMAGE_FORMAT_INVALID",
                    message="仅支持 GeoTIFF（.tif/.tiff）",
                )
            )
            continue
        dest = task_dir / filename
        # 同名文件不覆盖：加序号
        idx = 1
        while dest.exists():
            dest = task_dir / f"{Path(filename).stem}_{idx}{Path(filename).suffix}"
            idx += 1
        try:
            _save_stream(upload.file, dest, limit_bytes)
            meta = read_geotiff_meta(dest)
        except AppError as e:
            failed.append(UploadFailure(filename=filename, code=e.code, message=e.message))
            continue
        except Exception:
            dest.unlink(missing_ok=True)
            failed.append(
                UploadFailure(filename=filename, code="INTERNAL_ERROR", message="保存失败")
            )
            continue

        image = Image(
            task_id=task.id,
            filename=dest.name,
            file_path=str(dest),
            size_bytes=dest.stat().st_size,
            width=meta["width"],
            height=meta["height"],
            crs=meta["crs"],
            resolution_m=meta["resolution_m"],
            bbox="SRID=4326;" + _polygon_wkt(meta["bbox"]),
            patches_count=meta["patches_count"],
            captured_at=meta["captured_at"],
        )
        db.add(image)
        db.flush()

        try:
            image.preview_path = make_preview(
                dest, Path(settings.PREVIEW_DIR) / f"{image.id}.png"
            )
        except Exception:
            # 预览失败不影响上传成功，前端回退到 501/占位
            image.preview_path = None
        db.flush()
        uploaded.append(to_image_out(image))

    if uploaded:
        _refresh_task_bbox(db, task)
        if task.status == "pending":
            transition(task, "uploading")
    db.flush()
    return UploadResult(uploaded=uploaded, failed=failed)


def _polygon_wkt(bbox: list[float]) -> str:
    west, south, east, north = bbox
    return (
        f"POLYGON(({west} {south},{east} {south},{east} {north},"
        f"{west} {north},{west} {south}))"
    )


def _refresh_task_bbox(db: Session, task: Task) -> None:
    """任务 bbox = 所有影像 bbox 的并集外接矩形（4326）。"""
    row = db.execute(
        select(
            func.ST_XMin(func.ST_Envelope(func.ST_Collect(Image.bbox))),
            func.ST_YMin(func.ST_Envelope(func.ST_Collect(Image.bbox))),
            func.ST_XMax(func.ST_Envelope(func.ST_Collect(Image.bbox))),
            func.ST_YMax(func.ST_Envelope(func.ST_Collect(Image.bbox))),
        ).where(Image.task_id == task.id)
    ).one()
    if row[0] is None:
        return
    west, south, east, north = (float(v) for v in row)
    from geoalchemy2.functions import ST_GeomFromText

    db.execute(
        Task.__table__.update()
        .where(Task.__table__.c.id == task.id)
        .values(bbox=ST_GeomFromText(_polygon_wkt([west, south, east, north]), 4326))
    )
    db.refresh(task)


# ---------------------------------------------------------------- 删除


def list_images(db: Session, task: Task) -> list[Image]:
    return list(
        db.execute(
            select(Image).where(Image.task_id == task.id).order_by(Image.created_at.asc())
        ).scalars()
    )


def get_image(db: Session, image_id: UUID) -> Image:
    image = db.get(Image, image_id)
    if image is None:
        raise not_found("影像")
    return image


def delete_image(db: Session, image: Image, task: Task) -> None:
    Path(image.file_path).unlink(missing_ok=True)
    if image.preview_path:
        Path(image.preview_path).unlink(missing_ok=True)
    db.delete(image)
    db.flush()
    remaining = db.execute(
        select(func.count()).select_from(Image).where(Image.task_id == task.id)
    ).scalar_one()
    if remaining == 0:
        _reset_bbox(db, task)
        if task.status in ("uploading", "failed"):
            transition(task, "pending")
    else:
        _refresh_task_bbox(db, task)
    db.flush()


def _reset_bbox(db: Session, task: Task) -> None:
    db.execute(
        Task.__table__.update().where(Task.__table__.c.id == task.id).values(bbox=None)
    )
    db.refresh(task)


def ensure_can_upload(task: Task) -> None:
    from app.task_state import ensure_action

    ensure_action(task, "upload")


def validate_task_images_exist(db: Session, task: Task) -> None:
    count = db.execute(
        select(func.count()).select_from(Image).where(Image.task_id == task.id)
    ).scalar_one()
    if count == 0:
        raise validation_error("任务还没有影像，无法启动分析")
