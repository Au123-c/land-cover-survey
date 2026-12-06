"""PDF 报告：状态存 Redis（7 天），文件落 /data/reports（契约 §4.7，guide §6.2）。

不建 report 表——报告是一次性产物，用 Redis 记录状态足够，也避免再加一张表。
"""
import base64
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

import redis

from app.config import settings
from app.constants import CLASS_NAMES

REPORT_TTL = 7 * 24 * 3600

_FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    str(Path(__file__).resolve().parents[2] / "assets" / "fonts" / "NotoSansSC-Regular.ttf"),
]


def _redis() -> redis.Redis:
    return redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)


def _key(task_id: str, report_id: str) -> str:
    return f"report:{task_id}:{report_id}"


def report_path(report_id: str) -> Path:
    return Path(settings.REPORT_DIR) / f"{report_id}.pdf"


# ---------------------------------------------------------------- 状态


def create_report(task, version: int | None, snapshot: str | None) -> dict:
    from app.utils_time import now_iso  # 局部导入，避免循环

    # 用标准带连字符形式：Contract 里 Report.id 是 UUID，响应会把 hex 规范化成带连字符，
    # 若这里存 hex，客户端拿回来的 id 就再也对不上 Redis 键了。
    report_id = str(uuid4())
    target = int(version if version is not None else task.current_version)
    created = now_iso()
    payload = {
        "id": report_id,
        "task_id": str(task.id),
        "version": target,
        "status": "pending",
        "download_url": None,
        "error": None,
        "created_at": created,
    }
    _redis().setex(_key(str(task.id), report_id), REPORT_TTL, json.dumps(payload))

    from app.tasks.report_task import generate_report

    generate_report.delay(str(task.id), target, report_id, snapshot)
    return payload


def get_report(task_id: str, report_id: str) -> dict:
    from app.errors import not_found

    raw = _redis().get(_key(task_id, report_id))
    if raw is None:
        raise not_found("报告")
    data = json.loads(raw)
    if data.get("status") == "ready":
        data["download_url"] = f"{settings.API_PREFIX}/tasks/{task_id}/report/{report_id}?download=1"
    return data


def mark_ready(task_id: str, report_id: str) -> None:
    r = _redis()
    raw = r.get(_key(task_id, report_id))
    if raw is None:
        return
    data = json.loads(raw)
    data["status"] = "ready"
    data["download_url"] = f"{settings.API_PREFIX}/tasks/{task_id}/report/{report_id}?download=1"
    r.setex(_key(task_id, report_id), REPORT_TTL, json.dumps(data))


def mark_failed(task_id: str, report_id: str, error: str) -> None:
    r = _redis()
    raw = r.get(_key(task_id, report_id))
    data = json.loads(raw) if raw else {"id": report_id, "task_id": task_id, "version": 0}
    data.update(status="failed", error=error[:500])
    r.setex(_key(task_id, report_id), REPORT_TTL, json.dumps(data))


# ---------------------------------------------------------------- PDF


def _register_cjk_font() -> str | None:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    for candidate in _FONT_CANDIDATES:
        if not os.path.exists(candidate):
            continue
        try:
            pdfmetrics.registerFont(TTFont("CJK", candidate))
            return "CJK"
        except Exception:
            continue
    return None


def build_pdf(db, task, version: int, report_id: str, snapshot: str | None) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (Image as RLImage, Paragraph, SimpleDocTemplate,
                                    Spacer, Table, TableStyle)

    from app.services import export_service, stats_service

    data = export_service.report_data(db, task, version)
    font = _register_cjk_font()
    font_name = font or "Helvetica"

    def text_of(value) -> str:
        """没有中文字体时降级成英文类名，避免变成方块。"""
        if font is not None:
            return str(value)
        table = {v[1]: v[0] for v in CLASS_NAMES.items()} if isinstance(CLASS_NAMES, dict) else {}
        return table.get(str(value), str(value))

    out = report_path(report_id)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out), pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title=text_of(task.name),
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], fontName=font_name, fontSize=18)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontName=font_name, fontSize=13)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontName=font_name, fontSize=10)

    story = [Paragraph(text_of(task.name), h1), Spacer(1, 6)]

    owner = data["task"].owner
    story.append(
        Paragraph(
            text_of(
                f"负责人：{owner.username}    版本：v{version}    "
                f"状态：{data['task'].status}    "
                f"生成时间：{datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC"
            ),
            body,
        )
    )
    story.append(Spacer(1, 10))

    if snapshot:
        try:
            raw = base64.b64decode(snapshot.split(",")[-1])
            snap_path = Path(settings.REPORT_DIR) / f"{report_id}.png"
            snap_path.write_bytes(raw)
            story += [RLImage(str(snap_path), width=170 * mm, height=95 * mm), Spacer(1, 8)]
        except Exception:
            pass

    story.append(Paragraph(text_of("一、影像清单"), h2))
    image_rows = [["文件名", "尺寸", "分辨率(m)", "图幅块数"]]
    for img in data["images"]:
        image_rows.append(
            [
                text_of(img.filename),
                f"{img.width}x{img.height}",
                f"{img.resolution_m:.2f}" if img.resolution_m else "-",
                str(img.patches_count),
            ]
        )
    story.append(_table(image_rows, Table, TableStyle, colors, font_name))
    story.append(Spacer(1, 10))

    story.append(Paragraph(text_of("二、面积统计"), h2))
    stat_rows = [["类别", "面积(m²)", "面积(亩)", "图斑数", "占比"]]
    for item in data["stats"].items:
        stat_rows.append(
            [
                text_of(CLASS_NAMES.get(item.class_id, item.class_id))
                if isinstance(CLASS_NAMES, dict)
                else str(item.class_id),
                f"{item.area_m2:,.2f}",
                f"{item.area_mu:,.2f}",
                str(item.polygon_count),
                f"{item.ratio * 100:.1f}%",
            ]
        )
    stat_rows.append(
        ["合计", f"{data['stats'].total_area_m2:,.2f}", f"{data['stats'].total_area_mu:,.2f}", "", "100%"]
    )
    story.append(_table(stat_rows, Table, TableStyle, colors, font_name))
    story.append(Spacer(1, 10))

    story.append(Paragraph(text_of("三、版本与审核记录"), h2))
    hist = [["版本", "类型", "说明", "时间"]]
    for v in data["versions"]:
        hist.append(
            [
                f"v{v.version}",
                text_of(v.change_type),
                text_of((v.change_log or "")[:40]),
                f"{v.changed_at:%Y-%m-%d %H:%M}" if v.changed_at else "-",
            ]
        )
    for review, user in data["reviews"]:
        hist.append(
            [
                f"v{review.version}",
                text_of(review.action),
                text_of((review.comment or "")[:40]),
                f"{review.created_at:%Y-%m-%d %H:%M}" if review.created_at else "-",
            ]
        )
    story.append(_table(hist, Table, TableStyle, colors, font_name))

    doc.build(story)
    return out


def _table(rows, Table, TableStyle, colors, font_name):
    table = Table(rows, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), font_name),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F0F0F0")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#BBBBBB")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
            ]
        )
    )
    return table
