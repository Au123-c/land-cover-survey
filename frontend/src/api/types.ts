// v1.0 类型：与 docs/00-api-contract.md、backend/app/schemas.py 对齐。
export type Role = 'surveyor' | 'reviewer' | 'admin';
export type TaskStatus = 'pending' | 'uploading' | 'inferring' | 'reviewing' | 'done' | 'failed';
export type InferStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';

export interface User { id: string; username: string; role: Role }
export interface Token { access_token: string; refresh_token: string; token_type: 'bearer'; user: User }
export interface Task {
  id: string; name: string; description: string | null; owner_id: string;
  status: TaskStatus; deadline: string | null; current_version: number;
  created_at: string; updated_at: string;
}
export interface Image {
  id: string; task_id: string; filename: string; width: number; height: number;
  file_size: number | null; crs: string | null; patches_count: number; uploaded_at: string;
}
export interface Polygon {
  feature_id: string; class_id: number; confidence: number | null;
  geometry: GeoJSON.MultiPolygon; source: 'ai' | 'manual';
  modified_by: string | null; area_m2: number | null;
}
export interface StatsRow { class_id: number; class_name: string; polygon_count: number; area_m2: number; area_mu: number }
export interface Progress {
  status: InferStatus; percent: number; patches_done: number; patches_total: number;
}
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }
export interface Review {
  id: string; task_id: string; version: number; reviewer_id: string;
  decision: 'approved' | 'rejected'; comment: string | null; created_at: string;
}
