# LAI-LCS · 低空航拍城乡地表覆盖智能调查与编辑系统

5 人协作仓库骨架。**每个人从下面的"开工清单"找自己的第一条任务**,文件头注释都标了【负责人】。

## 开工清单(按顺序执行,前后有依赖)

### 第 0 步(所有人,半小时)
1. 克隆本仓库,`git checkout -b feature/你的模块`
2. 装好 Docker Desktop;B 另装 CUDA 环境(有 GPU 的话)
3. **通读 `docs/00-项目说明.md`(10 分钟,看懂项目全貌)**——不清楚项目在干嘛的先读这个
4. 再读: `任务清单-按人.md`(你的那节) + `课设说明.md` 对应功能章

### D(数据库/DevOps)—— 大家都等你的 compose 和表
- [ ] 生成两份环境变量:`cp .env.example .env`(根目录,compose 插值 db 密码用)+ `cp backend/.env.example backend/.env`,**两处 DB_PASSWORD 保持一致**(或直接 `./start.sh` 自动生成)
- [ ] `docker compose up -d` 六容器起得来(先注释掉 inference 的 GPU deploy 段)
- [ ] `docker compose exec backend alembic upgrade head` 建表
- [ ] 执行 `app/db/init/02-procedures.sql` 建存储过程
- [ ] 验收: `SELECT * FROM sp_recalc_task_stats('<任一uuid>')` 不报错;迁移自带种子账号 admin/admin123 能 POST /auth/login 登录成功
- [ ] `db/database.py` 连接池 + sync_session(celery 用)
- [ ] `routers/polygons.py` + `routers/stats.py`(空间 SQL:视口裁剪/面积/存储过程调用)
- [ ] 备份演练跑通留痕 `docs/backup-drill.md`;k6 压测数据给 E
- 已就绪文件: `docker-compose.yml` / `app/db/schema/01-tables.sql` / `app/db/init/*.sql` / `app/alembic/*` / `app/db/models.py`(已完整,你 review) / `scripts/backup_db.sh` / `scripts/restore_db.sh`

### B(AI 推理 + 矢量化)—— mock 模式必须最先跑通,A 和 C 都在等它
- [ ] `python scripts/make_test_geotiff.py ../droneseg/backend/uploads/DJI_xxx.JPG test.tif` 造测试数据
- [ ] 实现 `app/inference/server.py` 的 `MODEL_VARIANT=mock` 分支(随机 7 类 mask)
- [ ] `app/services/vectorize_service.py` 矢量化三函数(**坐标换算必须写单测**)
- [ ] 再做 `tile.py` 切片和 `model_wrapper.py`(真模型可后置)
- [ ] `training/` 组合 mmseg 官方 LoveDA 配置(参考 training/README.md)

### A(组长/后端编排)—— 等 D 的库 + B 的 mock 推理
- [ ] 本地跑通 backend,确认 /docs 32 个接口可见(501 也算成功,全组信心锚点)
- [ ] `routers/auth.py` JWT 登录(第一个真实接口)
- [ ] `routers/tasks.py` 任务 CRUD + `tasks/inference_task.py` Celery 流程
- [ ] 组长职责:契约维护、PR 合并验收、盯两个硬日期

### C(前端)—— 不等任何人,先 mock 数据开发
- [ ] `cd frontend && npm install && npm run dev`(本地 dev 已配 /api 代理)
- [ ] 从 `../droneseg/frontend/src/components/` 搬 UploadZone / SegMaskOverlay / MapViewer(读代码重写,勿复制文件——无 LICENSE)
- [ ] `MapCanvas.tsx` 接 leaflet-geoman-free 画笔 + 自制撤销栈
- [ ] 接口契约到了把 `api/endpoints.ts` 的 `USE_MOCK` 改为 false,mock 分支清掉(只动这一个文件)

### E(测试/文档/导出)—— 与开发并行,不是收尾
- [ ] `routers/exports.py` 导出三格式(边实现边写测试,这是你的代码贡献)
- [ ] `docs/02-srs.md` 三种需求建模图(用例/DFD/状态机——状态机直接抄 tasks.py 的 VALID_TRANSITIONS,保证图文一致)——评分硬指标
- [ ] 每完成一个模块,把验收结果写进 `docs/09-testing.md`
- [ ] `tests/load/k6_smoke.js` 压测用例(执行靠 D 的环境)

## 常用命令
```bash
./start.sh          # 一键起全部(或 start.bat)
docker compose logs -f backend   # 看后端日志
docker compose logs -f worker    # 看 Celery 日志
```

## 合规红线
`../droneseg` 参考仓库**无 LICENSE**——只读、学思路,所有落到本仓库的代码自己敲,
注释里注明"参考 DroneSeg 的 XX 实现"。

## 验收锚点
每阶段验收标准见 `../改造方案.md`(AC-01~08);评分对照见 `../团队分工方案.md` §6。
