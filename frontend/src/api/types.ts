// 【负责人 C】类型定义——与 app/schemas.py(Pydantic)/docs/00-api-contract.md 逐字段对齐。
// ⚠️ 后端 JSON 输出是 snake_case(FastAPI 默认,schemas.py 无 camelCase 别名):
//    前端所有取值必须用 task.current_version / polygon.class_id,不要写 camelCase!
export type Role = 'surveyor' | 'reviewer' | 'admin';
export type TaskStatus = 'pending' | 'uploading' | 'inferring' | 'reviewing' | 'done' | 'failed';

export interface Task {
  id: string;
  name: string;
  description: string | null;
  owner_id: string;
  status: TaskStatus;
  deadline: string | null;      // ISO date
  current_version: number;
  created_at: string;
  updated_at: string;
}

export interface Image {
  id: string;
  task_id: string;
  filename: string;
  width: number;
  height: number;
  file_size: number | null;
  crs: string | null;
  patches_count: number;
  uploaded_at: string;
}

export interface Polygon {
  id: string;
  task_id: string;
  version: number;
  class_id: number;             // 1..7(人工/AI 均不收 0/8,见契约 §5)
  confidence: number | null;
  geometry: GeoJSON.MultiPolygon;
  source: 'ai' | 'manual';
  modified_by: string | null;
  area_m2: number | null;
}

export interface StatsRow {
  class_id: number;
  class_name: string;
  polygon_count: number;
  area_m2: number;
  area_mu: number;
}

export interface Progress {
  // 与 schemas.py ProgressOut / 契约 §3 逐字段一致;task_id 由调用方自持(URL 里就有)
  status: 'pending' | 'running' | 'succeeded' | 'failed' | 'cancelled';
  progress: number;             // ⚠️ 0..1(契约示例 0.73),前端显示时 *100 取整
  patches_done: number;
  patches_total: number;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
}
