// 【负责人 C】类型定义,与 A 的接口契约(OpenAPI)对齐
export type Role = 'surveyor' | 'reviewer' | 'admin';
export type TaskStatus = 'pending' | 'uploading' | 'inferring' | 'reviewing' | 'done' | 'failed';

export interface Task {
  id: string;
  name: string;
  status: TaskStatus;
  currentVersion: number;
  ownerId: string;
}
export interface Polygon {
  id: string;
  taskId: string;
  version: number;
  classId: number;
  confidence: number | null;
  geometry: GeoJSON.MultiPolygon;
  source: 'ai' | 'manual';
}
