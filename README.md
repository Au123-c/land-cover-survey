# LAI-LCS · 低空航拍城乡地表覆盖智能调查与编辑系统

导入 GeoTIFF → AI 分割 7 类 → 地图叠加 → 画笔修正 → 面积统计 → 导出 GeoJSON/SHP/KML → 版本追溯。
本地部署 Web GIS，`docker compose` 一键起六容器。

| 层 | 技术 |
|---|---|
| 前端 | React 18 + Vite 5 + TS 5.3 · leaflet 1.9.4 + react-leaflet 4.2.1 + @geoman-io/leaflet-geoman-free · echarts 5.4.3 · zustand |
| 后端 | **Java 17** · Spring Boot 3.2.5（Web / JDBC / Data Redis / WebSocket）· JJWT 0.12 · GeoTools 30.2 · OpenPDF |
| 推理 | **Java 17** · Spring Boot 3.2.5 内部服务（mock 先行；`MODEL_VARIANT=mock`） |
| 数据 | PostgreSQL 15.4 + PostGIS 3.3.4（7 表 + 4 个存储过程）· Redis 7.2 |

> 2026-12-06 技术栈变更：原 Python（FastAPI/Celery）实现整体归档到分支
> `legacy/python-backend`，契约、数据库与存储过程保持不变。

---

## 当前进度（2026-12-06）

| 模块 | 状态 |
|---|---|
| 数据库 | ✅ 7 表 + 4 函数（`sp_commit_version` / `sp_restore_version` / `sp_recalc_task_stats` / `fn_area_m2`），`db/*.sql` 一键建库 |
| 后端 32 接口 | ✅ 全部实现（Spring Boot），契约 §7 十三步闭环端到端跑通 |
| 推理（mock） | ✅ Java mock：8×8 网格、进度走 Redis pub/sub、回调落 `/data/results` |
| 推理（真模型） | ⏳ mmseg/PyTorch 无法在 JVM 内运行，需 ONNX/TorchScript 或独立 Python 边车（课设允许降级） |
| 前端 | ⏳ 10 个页面仍是壳，API 层与类型已就绪 |
| 测试 | ✅ **99 个用例全绿**（38 单元 + 61 接口级集成：认证/任务/上传/版本/统计/导出/WS/PDF/错误路径），另有 `scripts/e2e.ps1` 十四步端到端验收 |
| 训练 | ⏳ LoveDA 配置就绪，权重未训 |

---

## 快速开始（本机无 GPU 也能跑）

```powershell
git clone https://github.com/TCWJH/Low-Altitude-Aerial-Survey-and-Smart-Editing-System-for-Urban-and-Rural-Land-Cover.git lailcs
cd lailcs

# 配置一律走环境变量（仓库不提交任何密钥文件；DB_PASSWORD 必填）
$env:DB_PASSWORD='changeme'; $env:INTERNAL_TOKEN='dev-internal-token'

# 1) 建库建表 + 存储过程
docker compose up -d db redis
docker cp db/01-tables.sql lailcs-db-1:/tmp/01.sql
docker cp db/02-procedures.sql lailcs-db-1:/tmp/02.sql
docker exec lailcs-db-1 psql -U lailcs -d lailcs -f /tmp/01.sql
docker exec lailcs-db-1 psql -U lailcs -d lailcs -f /tmp/02.sql

# 2) 构建并启动全部服务（首次构建约 10~15 分钟，Maven 依赖多）
docker compose up -d --build
# 前端 http://localhost:3000   后端 http://localhost:8000/api/v1/health
# 推理 http://localhost:8001/infer/health

# 3) 种子账号（admin/admin123、surveyor1/123456、reviewer1/123456）
#    后端启动时会自动补，幂等；不想要就设 app.seed-enabled=false
```

Maven 走阿里云镜像（`backend/Dockerfile` 里的 `MAVEN_MIRROR`，注意主机名是
`maven.aliyun.com`；`mirrors.aliyun.com/repository/public` 对 Maven 路径返回 404）。

### 跑测试与端到端验收

```powershell
# 一次性跑全部 99 个用例（单元 + 接口级集成）。集成测试需要本机 5432/6379 可达：
#   docker compose up -d db redis
cd backend; mvn test; cd ..
# 期望：Tests run: 99, Failures: 0, Errors: 0

# 先造一张测试 GeoTIFF（2048×1536，EPSG:32650）
cd backend; mvn -q test -Dtest=MakeTifTest; cd ..

# 十四步闭环：登录→建任务→上传→推理→进度→多边形增改删→统计→版本→审核→导出→PDF 报告
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\e2e.ps1
# 期望输出：E2E OK: 契约 §7 十三步闭环 + PDF 报告全部通过
```

> 集成测试（`*IT`）默认会被 surefire 跳过，本项目在 `pom.xml` 里显式把 `**/*IT.java`
> 加进 includes，所以 `mvn test` 就是全量回归，不会出现"看着全绿其实没跑接口"。
>
> `scripts/e2e.ps1` 是 UTF-8 **BOM** 文件：Windows PowerShell 5.1 读无 BOM 的
> `.ps1` 会按 GBK 解码，中文注释会把字符串引号吃掉、脚本语法直接崩。

---

## 目录

```
db/                01-tables.sql / 02-procedures.sql / smoke.sql（语言无关，唯一 DDL 源）
backend/           Spring Boot 后端（com.lailcs.{web,service,repo,dto,domain,security,config,common}）
inference/         Spring Boot 推理服务（mock；真模型待接 ONNX）
frontend/          React 前端（src/{pages,components,api,stores,utils}）
scripts/e2e.ps1    契约 §7 十三步验收脚本
docs/
  ├─ 00-api-contract.md    ← 32 接口契约（唯一规格源）
  ├─ 00-backend-guide.md   ← 后端实现指南（Python 时代的实现细则，Java 侧按契约与 db/ 对齐）
  └─ team/                 ← 分工方案、任务书、交接包
training/          LoveDA 训练配置
docker-compose.yml
```

---

## 协作方式

- 分支：`main` 为稳定分支；个人在 `feat/<模块>` 上改，**提 PR 后由对方 review 再合并**，不要直接 push `main`。
- 字段、错误码、状态码以 `docs/00-api-contract.md` 为准；对不上就是代码错，不是文档错。
  - 错误体是**扁平** `{"code","message","details"}`（不是 `{"error":{...}}`）。
  - `Progress.status` 是**推理状态**（`queued/running/succeeded/failed/cancelled/null`），不是任务状态。
  - 对外的多边形 ID 是 `feature_id`（不是 `polygons.id` 行主键）。
- 分层铁律：controller 不写 SQL；面积只走 `fn_area_m2`（椭球面积）；写库只走 `sp_commit_version`；状态迁移只走 `TaskState`。
- 改了 `service/` 或 worker 代码后**必须重启 worker 容器**（没有热重载）：
  `docker compose restart worker`，或开发期 `docker cp backend/target/lailcs-backend.jar lailcs-worker-1:/app/app.jar && docker restart lailcs-worker-1`。

---

## 合规红线

- 权重必须用**公开 LoveDA 数据集**（MIT，7 类，5987 张）独立训练，不得复用比赛侧 AIC 权重。
- 参考仓库 `droneseg`（无 LICENSE）**只读思路、禁止复制源码**；借鉴处注释注明"参考 DroneSeg 的 XX 实现"。
- 仓库内不提交任何密钥、数据文件、模型权重（`.gitignore` 已覆盖）。
