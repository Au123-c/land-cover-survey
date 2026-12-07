# 软件课设

低空航拍城乡地表覆盖智能调查与编辑系统（LAI-LCS）。调查员上传带坐标的航片，在地图上核对建筑、道路、水体等七类地表覆盖，修改图斑后交给审核员。审核通过的任务进入管理员归档视图，可导出面积表、图表和 GIS 成果。

本仓库整合小组成员的前端、后端、推理服务、数据库脚本和课设文档。前端沿用小组的 AI Studio 作品，后端沿用 TCWJH 仓库的 Java 实现。分割流程参考 DroneSeg，当前跟随仓库启动的是模拟推理服务，生成的图斑用于测试流程。真实调查需要经验证的模型和人工核准。[前端原项目](https://ai.studio/apps/7feef4dc-a1f9-4e29-8cb4-42aad6047268) · [小组后端原仓库](https://github.com/TCWJH/Low-Altitude-Aerial-Survey-and-Smart-Editing-System-for-Urban-and-Rural-Land-Cover) · [DroneSeg 参考项目](https://github.com/fahadsid1770/droneseg)

## 小组成员首次启动

准备 Git 和支持 `docker compose up --wait` 的 Docker Compose v2。Windows 可使用 Docker Desktop 的 Linux 容器模式。首次构建需要下载基础镜像及 npm、Maven 依赖。每名成员在自己的电脑上启动时，任务和上传的影像分别保存在各自的 Docker 数据卷中。

1. 在当前仓库的 **Code → HTTPS** 复制地址，执行 `git clone <复制的地址>`。打开克隆出的项目根目录，确认能看到 `docker-compose.yml`。
2. Windows PowerShell 执行 `Copy-Item .env.example .env`；macOS 或 Linux 执行 `cp .env.example .env`。在本机的 `.env` 填写数据库密码 `DB_PASSWORD`、至少 32 个 ASCII 字符的随机签名密钥 `JWT_SECRET`，以及独立的随机内部令牌 `INTERNAL_TOKEN`。保留这些值供本机后续重启使用。`.env` 由 Git 忽略。
3. Windows 执行 `.\start.bat`；macOS 或 Linux 执行 `bash start.sh`。脚本调用 Compose 构建并启动 db、redis、backend、worker、inference、frontend 六个服务；空库由后端初始化。已有任务随数据卷保留。
4. 浏览器打开 [软件课设](http://127.0.0.1:3000)。首次体验可选“注册调查员”。审核与归档使用初始化的演示账号，三个角色的初始登录信息见 [SeedConfig.java](backend/src/main/java/com/lailcs/config/SeedConfig.java)。

默认部署仅监听本机。成功启动后可用 `docker compose ps` 查看服务，或检查 [后端健康状态](http://127.0.0.1:8000/api/v1/health) 和 [推理服务健康状态](http://127.0.0.1:8001/infer/health)。如有错误，在项目根目录执行 `docker compose logs --tail 100 backend worker inference frontend`。端口 3000、8000、8001、5432、6379 需可用。停止时执行 `docker compose down`，下次启动会使用原数据卷。

项目原部署电脑也可以继续使用 `start-local.cmd`。这个入口依赖该电脑已有的 PostgreSQL/PostGIS、Redis、打包产物和 `.local-runtime` 运行目录。小组成员初次克隆请使用上面的 Compose 入口。

## 用样片验收

1. 以调查员身份新建任务并上传 [Davis 航片](测试数据/Davis-USGS-NAIP.tif)，等待预览后开始分析。
2. 进度完成后进入地图编辑，修改一块图斑的类别，保存，查看更新后的版本与面积。
3. 提交审核后以审核员登录，在审核工作台批准；管理员在归档中查看对应任务。
4. 在统计页下载 CSV 或 PNG。CSV 可用 WPS 表格查看，GeoJSON、KML 或 Shapefile 可用 GIS 工具查看。

### 人工调查、质检与交付

- 在任务详情上传地理配准的 GeoTIFF 后，调查员可点“开始人工绘图”。传齐影像后确认进入编辑器，沿地块落点，闭合后选择类别保存。系统为每次保存记录版本。
- 打开“调查范围与质检”，沿实际作业区描边，或从一景影像的边界开始。保存后选择图斑版本，运行质检，在地图上定位漏绘、重叠和越界区域。覆盖率使用范围内图斑的并集面积，范围修订和图斑版本分别记录。
- 在“版本对比”选择基准及对照版本，按变更类型筛选，点清单定位。调查员可在可编辑任务中填写原因，把历史版本恢复为新的工作版本。
- 在“调查报告”选择版本，勾选是否附上图斑分布图，生成并下载 PDF，可用 WPS 或浏览器打开。PDF 的分类面积按图斑汇总。
- 上述工具使用真实后端和 PostGIS。在已有库上启动新版后端会自动创建调查范围表。自管数据库且关闭自动初始化时，请执行 `db/03-survey-areas.sql`。

## 开发与协作

本次整合基于小组后端提交 `23dc7ad`，保留前端同学提供的工作台和本地联调后的编辑、进度与导出修复。后续提交从本仓库的整合版本开始。[查看原始后端提交](https://github.com/TCWJH/Low-Altitude-Aerial-Survey-and-Smart-Editing-System-for-Urban-and-Rural-Land-Cover/commit/23dc7ad81c4189429c55df6ea29711bf5533adc1)

| 目录 | 主要内容 |
| --- | --- |
| [frontend](frontend/) | React、TypeScript、Vite、Leaflet 和 ECharts，含真实 API 客户端和前端演示模式 |
| [backend](backend/) | Java 17、Spring Boot、认证、任务、空间编辑、版本、审核与导出 |
| [inference](inference/) 和 [training](training/) | Java 模拟推理服务与单独的 LoveDA 训练配置 |
| [db](db/) | PostgreSQL / PostGIS 建表、版本和面积计算函数 |
| [docs](docs/) 和 [docs/team](docs/team/) | 课设说明、接口契约、分工和交接文档 |
| [scripts](scripts/) 和 [tests](tests/) | 启动与流程验收相关脚本 |

- 前端热更新步骤见 [前端开发说明](frontend/README.md)。前后端联调以 [接口契约](docs/00-api-contract.md) 和当前 Java Controller 为依据。
- 新功能的页面交互、接口建议和验收场景见 [地表覆盖调查功能扩展与前端开发方案](<docs/软件课设 地表覆盖调查功能扩展与前端开发方案.docx>)。
- 建议在各自的功能分支开发，以 Pull Request 合并到主分支。在 PR 中写明修改入口、触及的接口及可复现的验收步骤。Java 集成测试会清空测试库的业务表，只能连接独立的测试数据库，例如 `lailcs_it`。
