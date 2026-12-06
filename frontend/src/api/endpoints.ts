// v1.0 全组 API 调用清单：与 docs/00-api-contract.md 32 个接口逐项对应。
import { api } from './client';
import type { Page, Polygon, Progress, Task, Token, User } from './types';

export const USE_MOCK = false;

export const endpoints = {
  login: (username: string, password: string) => api.post<Token>('/auth/login', { username, password }),
  register: (body: { username: string; password: string; role: string }) => api.post<User>('/auth/register', body),
  me: () => api.get<User>('/auth/me'),
  refresh: (refresh_token: string) => api.post<Token>('/auth/refresh', { refresh_token }),
  createTask: (body: object) => api.post<Task>('/tasks', body),
  listTasks: (params?: { page?: number; page_size?: number; status?: string; keyword?: string }) => api.get<Page<Task>>('/tasks', { params }),
  getTask: (id: string) => api.get<Task>(`/tasks/${id}`),
  patchTask: (id: string, body: object) => api.patch<Task>(`/tasks/${id}`, body),
  deleteTask: (id: string) => api.delete(`/tasks/${id}`),
  submitTask: (id: string, comment?: string) => api.post<Task>(`/tasks/${id}/submit`, { comment }),
  reviewTask: (id: string, body: { action: 'approve' | 'reject'; comment?: string }) => api.post<Task>(`/tasks/${id}/review`, body),
  uploadImages: (taskId: string, files: File[]) => {
    const fd = new FormData(); files.forEach((file) => fd.append('files', file));
    return api.post(`/tasks/${taskId}/images`, fd);
  },
  listImages: (taskId: string) => api.get(`/tasks/${taskId}/images`),
  deleteImage: (imageId: string) => api.delete(`/images/${imageId}`),
  previewImage: (imageId: string) => api.get(`/images/${imageId}/preview`, { responseType: 'blob' }),
  startInfer: (taskId: string, body?: { model?: string; tta?: boolean; image_ids?: string[] }) => api.post(`/tasks/${taskId}/infer`, body ?? {}),
  getProgress: (taskId: string) => api.get<Progress>(`/tasks/${taskId}/progress`),
  cancelInfer: (taskId: string) => api.post(`/tasks/${taskId}/cancel`),
  listPolygons: (taskId: string, params?: { version?: number; bbox?: string; classes?: string; ids?: string }) => api.get(`/tasks/${taskId}/polygons`, { params }),
  createPolygon: (taskId: string, body: object) => api.post(`/tasks/${taskId}/polygons`, body),
  patchPolygon: (polygonId: string, body: object) => api.patch(`/polygons/${polygonId}`, body),
  deletePolygon: (polygonId: string) => api.delete(`/polygons/${polygonId}`),
  listVersions: (taskId: string) => api.get(`/tasks/${taskId}/versions`),
  getVersionPolygons: (taskId: string, version: number) => api.get(`/tasks/${taskId}/versions/${version}`),
  restoreVersion: (taskId: string, version: number, base_version: number, reason: string) => api.post(`/tasks/${taskId}/versions/${version}/restore`, { base_version, reason }),
  getStats: (taskId: string, params?: { version?: number; bbox?: string; ids?: string }) => api.get(`/tasks/${taskId}/stats`, { params }),
  exportTask: (taskId: string, format: 'geojson' | 'shp' | 'kml' | 'pdf', bbox?: string) => api.get(`/tasks/${taskId}/export`, { params: { format, bbox }, responseType: 'blob' }),
  startReport: (taskId: string) => api.post(`/tasks/${taskId}/report`),
  getReport: (taskId: string, reportId: string) => api.get(`/tasks/${taskId}/report/${reportId}`, { responseType: 'blob' }),
  listUsers: (params?: { page?: number; page_size?: number }) => api.get<Page<User>>('/users', { params }),
  patchUser: (userId: string, body: { role?: string; is_active?: boolean }) => api.patch<User>(`/users/${userId}`, body),
};

export function taskProgressUrl(taskId: string): string {
  const base = import.meta.env.VITE_API_BASE_URL || '/api/v1';
  return `${base.replace(/^http/, 'ws')}/ws/tasks/${taskId}/progress`;
}

export type { Polygon, Task };
