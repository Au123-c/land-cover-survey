# LAI-LCS · 低空航拍城乡地表覆盖智能调查与编辑系统

导入 GeoTIFF → AI 分割 7 类 → 地图叠加 → 画笔修正 → 面积统计 → 导出 GeoJSON/SHP/KML → 版本追溯。
本地部署 Web GIS，`docker compose` 一键起六容器。

| 层 | 技术 |
|---|---|
| 前端 | React 18 + Vite 5 + TS 5.3 · leaflet 1.9.4 + react-leaflet 4.2.1 + @geoman-io/leaflet-geoman-free · echarts 5.4.3 · zustand |
| 后端 | FastAPI 0.111 · SQLAlchemy 2.0 · Celery 5.4 · Redis 7.2 · Python 3.10.12 |
| 数据 | PostgreSQL 15.4 + PostGIS 3.3.4（7 表 + 4 个存储过程） |
| 推理 | FastAPI 内部服务（mock 先行，mmseg 1.2 + PyTorch 2.1 真模型可后置） |

---

## 当前进度（2026-12-06）

| 模块 | 状态 |
|---|---|
| 数据库 | ✅ 7 表 + 4 函数（`sp_commit_version` / `sp_restore_version` / `sp_recalc_task_stats` / `fn_area_m2`），alembic 可一键建库 |
| 后端 32 接口 | ✅ 全部实现，契约 §7 十三步闭环端到端跑通 |
| 后端测试 | ✅ `58 passed`、覆盖率 71%、`smoke.sql` 版本模型断言通过 |
| 推理（mock） | ✅ 8×8 网格 mock，进度走 Redis，回调落 `/data/results` |
| 推理（真模型） | ⏳ `tile.py` / `model_wrapper.py` 待实现（课设允许降级） |
| 前端 | ⏳ 10 个页面仍是壳，API 层与类型已就绪 |
| 训练 | ⏳ LoveDA 配置就绪，权重未训 |

---

## 快速开始（本机无 GPU 也能跑）

```powershell
git clone https://github.com/TCWJH/Low-Altitude-Aerial-Survey-and-Smart-Editing-System-for-Urban-and-Rural-Land-Cover.git lailcs
cd lailcs

# 配置一律走环境变量（本仓库不允许提交任何密钥文件）
$env:DB_PASSWORD='changeme'; $env:INTERNAL_TOKEN='dev-internal-token'

# 1) 起库 + 缓存
docker compose -f docker-compose.yml -f docker-compose.mock.yml up -d db redis

# 2) 建表 + 种子账号（admin/admin123、surveyor1/123456、reviewer1/123456）
docker run --rm --network lailcs_default -v ${PWD}\backend:/app -w /app `
  -e DATABASE_URL="postgresql+psycopg2://lailcs:changeme@db:5432/lailcs" -e PYTHONPATH=/app `
  lailcs-backend:dev alembic upgrade head

# 3) 起全部服务（mock 推理，无需 GPU）
docker compose -f docker-compose.yml -f docker-compose.mock.yml up -d
# 前端 http://localhost:3000   后端 http://localhost:8000/api/v1/health   文档 /docs
```

首次需构建后端镜像：`docker build --target base -t lailcs-backend:dev ./backend`（Dockerfile 已切国内 apt/pip 源）。

### 跑测试与验收

```powershell
# 单元测试（期望 58 passed）
docker run --rm --network lailcs_default -v ${PWD}\backend:/app -w /app `
  -e DATABASE_URL="postgresql+psycopg2://lailcs:changeme@db:5432/lailcs" `
  -e REDIS_URL="redis://redis:6379/0" -e PYTHONPATH=/app `
  lailcs-backend:dev python -m pytest app/tests -q

# 契约 §7 十三步端到端（期望 E2E OK）
docker exec lailcs-backend-1 python /app/scripts/e2e_p0.py

# 其它验收脚本：acceptance_b1.py（导出物）/ check_stats.py（统计）/ check_clip.py（裁剪）/ seed_users.py
```

---

## 目录

```
backend/           FastAPI 后端（app/{routers,services,db,tasks,inference}、alembic、tests、scripts）
frontend/          React 前端（src/{pages,components,api,stores,utils}）
docs/              规格与团队文档
  ├─ 00-api-contract.md    ← 32 接口契约（唯一规格源）
  ├─ 00-backend-guide.md   ← 后端实现指南
  ├─ 00-handoff-formats.md ← 前后端交接格式
  └─ team/                 ← 分工方案、两份任务书、交接包说明
training/          LoveDA 训练配置
docker-compose.yml / docker-compose.mock.yml（无 GPU 的 override）
```

---

## 协作方式

- 分支：`main` 为稳定分支；个人在 `feat/<模块>` 上改，**提 PR 后由对方 review 再合并**，不要直接 push `main`。
- 字段、错误码、状态码以 `docs/00-api-contract.md` 为准；对不上就是代码错，不是文档错。
- 分层铁律：路由不写 SQL；面积只走 `fn_area_m2`（椭球面积）；写库只走 `sp_commit_version`；状态迁移只走 `app/task_state.py`。
- 改了 `services/` 或 `tasks/` 之后**必须重启 worker**（celery 没有 `--reload`）。

---

## 合规红线

- 权重必须用**公开 LoveDA 数据集**（MIT，7 类，5987 张）独立训练，不得复用比赛侧 AIC 权重。
- 参考仓库 `droneseg`（无 LICENSE）**只读思路、禁止复制源码**；借鉴处注释注明"参考 DroneSeg 的 XX 实现"。
- 仓库内不提交任何密钥、数据文件、模型权重（`.gitignore` 已覆盖）。
