# API 契约 v0.1(冻结基线)

> **这是 A(实现)和 C(调用)的唯一对齐文件**。改任何一个字段,必须改这里 + 在群里说一声。
> 生成 OpenAPI:后端跑起来后 `http://localhost:8000/openapi.json` 为准,本文档是人工基线。

## 全局约定

- Base URL: `/api/v1`,前端通过 nginx 代理访问,本地 dev 走 vite proxy
- 认证: 所有接口(除 login/register)带 `Authorization: Bearer <token>`
- 统一响应包: 成功直接返回数据;失败返回 `{"detail": "人话错误信息"}`
- 时间: ISO 8601 字符串(`2026-12-01T08:00:00Z`)
- ID: UUID 字符串
- 状态码: 400 参数错 / 401 未登录 / 403 角色不符 / 404 不存在 / 409 业务冲突 / 500 服务端

### 角色权限矩阵

| 操作 | surveyor(调查员) | reviewer(审核员) | admin |
|---|---|---|---|
| 建任务/上传/触发推理 | ✅ | ✅ | ✅ |
| 画笔编辑多边形 | ✅(自己的任务) | ✅ | ✅ |
| 审核/提交完成 | ❌ | ✅ | ✅ |
| 注册用户/删除他人任务 | ❌ | ❌ | ✅ |

---

## 1. 认证(负责人 A / C 对接)

```
POST /auth/login          {username, password}
→ 200 {access_token, token_type: "bearer", user: {id, username, role}}

POST /auth/register       {username, password, role}   [admin only]
→ 201 {id, username, role}
→ 409 "用户名已存在"

GET  /auth/me
→ 200 {id, username, role}
```

## 2. 任务(F1)

```
POST   /tasks             {name, description?, deadline?}
→ 201 Task               同名 409

GET    /tasks?page=1&size=20&status=&keyword=
→ 200 {items: Task[], total, page, size}

GET    /tasks/{id}
→ 200 Task(含 images[] 摘要、current_version)

PATCH  /tasks/{id}        {name?, description?, deadline?}
→ 200 Task

DELETE /tasks/{id}        → 204(级联删除,C 需弹确认框)
```

Task 结构:
```json
{
  "id": "uuid", "name": "XX区调查", "description": "",
  "owner_id": "uuid", "status": "pending",
  "deadline": "2026-12-20", "current_version": 1,
  "created_at": "...", "updated_at": "..."
}
```
status 枚举: `pending → uploading → inferring → reviewing → done`,异常 `failed`。
**非法流转返回 409**——前端按钮按状态机置灰。

## 3. 影像(F2)

```
POST   /tasks/{id}/images     multipart file[](多文件)
→ 201 Image[]           无 CRS 的文件 400 "缺少地理参考,请上传 GeoTIFF"

GET    /tasks/{id}/images     → 200 Image[]
DELETE /images/{id}           → 204
```

Image: `{id, task_id, filename, width, height, file_size, crs, patches_count, uploaded_at}`

## 4. 推理(F3,异步)

```
POST /tasks/{id}/infer       {}   → 202 {inference_id, status: "pending"}
                                  非 uploading 状态 409

GET  /tasks/{id}/progress    → 200 {status, progress: 0.73, patches_done, patches_total}

POST /tasks/{id}/cancel      → 200 {status: "cancelled"}
                             语义: 取消的是推理(inferences 表),任务状态回 uploading,
                             前端复位按钮,允许重新触发
```

WebSocket: `ws://.../ws/tasks/{id}/progress`,每秒推送同 progress 结构。
**前端必须同时支持轮询兜底**(断线重连用,进度真相在 REST,WS 只做推送)。

## 5. 多边形(F4/F5/F6)

```
GET /tasks/{id}/polygons?version=&bbox=minLng,minLat,maxLng,maxLat&classes=1,2,3
→ 200 GeoJSON FeatureCollection(每个 feature.properties:
   {id, class_id, confidence, source, modified_by, area_m2})

POST /tasks/{id}/polygons    {class_id(1..7), geometry(GeoJSON Polygon 或 MultiPolygon)}
→ 201 Feature                class_id 0/8 不接受(0=忽略,8=vehicle 课设不产出,弹窗已灰禁)
                             后端自动 version+1(走存储过程),几何统一入库为 MultiPolygon
                             reviewer 角色才可调(surveyor 自己任务除外,按矩阵)

PATCH /polygons/{id}         {class_id?, geometry?}
→ 200 Feature                自动 version+1,change_log 记 "manual edit"

DELETE /polygons/{id}        → 204(软删)
```

## 6. 版本

```
GET /tasks/{id}/versions             → 200 Version[]  {version, change_type, changed_by, change_log, created_at}
GET /tasks/{id}/versions/{v}/polygons → 200 FeatureCollection
```

## 7. 统计(F7)

```
GET /tasks/{id}/stats?version=
→ 200 [{class_id, class_name, polygon_count, area_m2, area_mu}]
```

## 8. 导出/报告(F8)

```
GET  /tasks/{id}/export?format=geojson|shp|kml[&bbox=]
→ 200 文件流(Content-Disposition 附件)

POST /tasks/{id}/report       → 202 {report_id}
GET  /tasks/{id}/report/{rid} → 200 PDF 文件流
```

---

## C 的 mock 约定(契约没实现前)

- `frontend/src/mocks/` 下按上面结构造静态 JSON
- `api/endpoints.ts` 里留 `USE_MOCK` 开关,契约通了只改这一个文件
- **禁止**绕过 client 直接 fetch
