// 全组 API 调用清单(与 docs/00-api-contract.md 一一对应)。
// 【负责人 C】填空模式: 函数签名和返回类型已定,实现=一行 api.get/post;mock 阶段在这里换成本地 JSON。
import { api } from './client';
import type { Polygon, Task } from './types';

/** mock 开关(约定见 00-api-contract.md 末尾):true=读 src/mocks/ 静态 JSON;
 *  契约实现完成后改 false 并清掉各函数里的 mock 分支,只动本文件。 */
export const USE_MOCK = true;

export const endpoints = {
  // ---------- 认证 ----------
  login: (username: string, password: string) =>
    api.post('/auth/login', { username, password }), // -> {access_token, user}
  register: (body: { username: string; password: string; role: string }) =>
    api.post('/auth/register', body), // 201,admin only(P9 设置页)
  me: () => api.get('/auth/me'),

  // ---------- 任务 ----------
  createTask: (body: { name: string; description?: string; deadline?: string }) =>
    api.post<Task>('/tasks', body),
  listTasks: (params?: { page?: number; size?: number; status?: string; keyword?: string }) =>
    api.get('/tasks', { params }),
  getTask: (id: string) => api.get<Task>(`/tasks/${id}`),
  patchTask: (id: string, body: { name?: string; description?: string; deadline?: string }) =>
    api.patch<Task>(`/tasks/${id}`, body),
  deleteTask: (id: string) => api.delete(`/tasks/${id}`),

  // ---------- 影像 ----------
  uploadImages: (taskId: string, files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append('files', f));
    return api.post(`/tasks/${taskId}/images`, fd); // 无 CRS 文件后端 400
  },
  listImages: (taskId: string) => api.get(`/tasks/${taskId}/images`),
  deleteImage: (imageId: string) => api.delete(`/images/${imageId}`),

  // ---------- 推理(异步) ----------
  startInfer: (taskId: string) => api.post(`/tasks/${taskId}/infer`, {}), // 202
  getProgress: (taskId: string) => api.get(`/tasks/${taskId}/progress`),
  cancelInfer: (taskId: string) => api.post(`/tasks/${taskId}/cancel`),
  // WS: ws://<host>/ws/tasks/{taskId}/progress,payload 与 getProgress.data 同构

  // ---------- 多边形 ----------
  listPolygons: (taskId: string, params?: { version?: number; bbox?: string; classes?: string }) =>
    api.get(`/tasks/${taskId}/polygons`, { params }), // FeatureCollection
  createPolygon: (taskId: string, body: { class_id: number; geometry: object }) =>
    api.post(`/tasks/${taskId}/polygons`, body),
  patchPolygon: (polygonId: string, body: { class_id?: number; geometry?: object }) =>
    api.patch(`/polygons/${polygonId}`, body),
  deletePolygon: (polygonId: string) => api.delete(`/polygons/${polygonId}`),

  // ---------- 版本 / 统计 / 导出 ----------
  listVersions: (taskId: string) => api.get(`/tasks/${taskId}/versions`),
  getVersionPolygons: (taskId: string, v: number) =>
    api.get(`/tasks/${taskId}/versions/${v}/polygons`),
  getStats: (taskId: string, version?: number) =>
    api.get(`/tasks/${taskId}/stats`, { params: { version } }),
  exportTask: (taskId: string, format: 'geojson' | 'shp' | 'kml', bbox?: string) =>
    api.get(`/tasks/${taskId}/export`, { params: { format, bbox }, responseType: 'blob' }),
  startReport: (taskId: string) => api.post(`/tasks/${taskId}/report`), // 202 -> {report_id}(可降级项)
  getReport: (taskId: string, reportId: string) =>
    api.get(`/tasks/${taskId}/report/${reportId}`, { responseType: 'blob' }),
};

export type { Polygon, Task };
