# 软件课设

低空航拍城乡地表覆盖智能调查与编辑系统（LAI-LCS）。调查员上传带坐标的航片，在地图上核对建筑、道路、水体等七类地表覆盖，修改图斑后交给审核员。审核通过的任务进入管理员归档视图，可导出面积表、图表和 GIS 成果。

本仓库整合小组成员的前端、后端、推理服务、数据库脚本和课设文档。前端沿用小组的 AI Studio 作品，后端沿用 TCWJH 仓库的 Java 实现。分割流程参考 DroneSeg，当前跟随仓库启动的是模拟推理服务，生成的图斑用于测试流程。真实调查需要经验证的模型和人工核准。[前端原项目](https://ai.studio/apps/7feef4dc-a1f9-4e29-8cb4-42aad6047268) · [小组后端原仓库](https://github.com/TCWJH/Low-Altitude-Aerial-Survey-and-Smart-Editing-System-for-Urban-and-Rural-Land-Cover) · [DroneSeg 参考项目](https://github.com/fahadsid1770/droneseg)

## 小组成员首次启动

### Windows

1. 安装并打开 **Docker Desktop**，等左下角显示引擎已运行。项目使用 Linux 容器，PostGIS、Redis、Java 和前端依赖由 Docker 准备。[Docker Desktop 官方安装说明](https://docs.docker.com/desktop/setup/install/windows-install/)
2. 在本仓库点绿色 **Code → Download ZIP**，右键 ZIP 选择 **全部解压**。打开解压后能看到 `docker-compose.yml` 的文件夹。用 Git 的同学也可以克隆仓库。
3. 双击 **`start.bat`**。首次启动需要联网下载和构建，保留窗口直到提示“软件课设已就绪”。脚本会生成本机专用配置，启动六个服务，在首页、数据库和推理服务就绪后打开浏览器。新下载的副本双击 `start-local.cmd` 也会进入这套流程。
4. 用调查员账号 **`surveyor1`**、密码 **`123456`** 登录。点“新建调查任务”，上传仓库 `测试数据` 里的 `.tif`，即可查看地图、绘图、分析和导出。打开本机页面后可将它收藏。[打开本机软件课设](http://127.0.0.1:3000/)

已有 Git 副本可先在项目目录运行 `git pull --ff-only`。通过 ZIP 更新的同学，若已有 Docker 任务，应将原项目的 `.env` 复制到新目录再启动，以复用原数据库的登录配置。保管好此文件，每台电脑首次部署都会生成自己的密钥。原部署电脑拥有完整原生运行环境时，`start-local.cmd` 仍可启动原生服务。

### macOS 或 Linux

安装支持 `docker compose up --wait` 的 Docker Compose v2。解压或克隆仓库，在项目根目录执行 `cp .env.example .env`。填写独立的随机值 `DB_PASSWORD`、`JWT_SECRET`、`INTERNAL_TOKEN`，其中 `JWT_SECRET` 至少 32 个 ASCII 字符。执行 `bash start.sh`，然后打开本机页面。安装了 PowerShell 7 的成员也可执行 `pwsh ./scripts/start-compose.ps1 -NoOpen` 自动完成配置并检查服务。

每位成员的任务和影像保存在自己电脑的 Docker 数据卷。停止服务可在项目目录执行 `docker compose down`，再次运行启动脚本可继续工作。默认使用的本机端口为 3000、8000、8001、5432、6379。可用 `docker compose ps -a` 查看服务状态，或通过 `docker compose logs --tail 80` 查看启动失败的原因。[经前端访问数据库健康检查](http://127.0.0.1:3000/api/v1/health/db) · [推理服务健康检查](http://127.0.0.1:8001/infer/health)

## 用样片验收

1. 以调查员身份新建任务并上传 [Davis 航片](测试数据/Davis-USGS-NAIP.tif)，等待预览后开始分析。
2. 进度完成后进入地图编辑，修改一块图斑的类别，保存，查看更新后的版本与面积。
3. 提交审核后以审核员登录，在审核工作台批准；管理员在归档中查看对应任务。
4. 在统计页下载 CSV 或 PNG。CSV 可用 WPS 表格查看，GeoJSON、KML 或 Shapefile 可用 GIS 工具查看。

另有 [五张蒙特雷湾测试航片](测试数据/蒙特雷湾测试航片/)。01、02 为相邻农田，可放入同一个任务检查拼接处的田界。03 可练习建筑和道路编辑，04 可练习湿地覆盖质检，05 可练习海岸线勾绘与分类面积导出。[场景预览和测试步骤](测试数据/蒙特雷湾测试航片/使用说明.txt)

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
