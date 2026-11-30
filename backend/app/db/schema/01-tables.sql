-- LAI-LCS 6 张表 DDL(负责人 D,来源:代码实现.md §5)
-- 用途:alembic 管理的基线;也供 02 之后手工核对

-- === 6.1 用户表 ===
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL CHECK (role IN ('surveyor','reviewer','admin')),
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_users_username ON users(username);

-- === 6.2 任务表 ===
CREATE TABLE tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(50) NOT NULL,
    description TEXT,
    owner_id UUID NOT NULL REFERENCES users(id),
    status VARCHAR(20) DEFAULT 'pending'
        CHECK (status IN ('pending','uploading','inferring','reviewing','done','failed')),
    deadline DATE,
    bbox GEOMETRY(POLYGON, 4326),
    current_version INT NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_tasks_owner ON tasks(owner_id);
CREATE INDEX idx_tasks_status ON tasks(status);
CREATE INDEX idx_tasks_bbox ON tasks USING GIST(bbox);

-- === 6.3 影像表 ===
CREATE TABLE images (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    filename VARCHAR(255) NOT NULL,
    file_path TEXT NOT NULL,
    width INT NOT NULL,
    height INT NOT NULL,
    file_size BIGINT,
    crs VARCHAR(20),
    bbox GEOMETRY(POLYGON, 4326),
    patches_count INT DEFAULT 0,
    uploaded_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_images_task ON images(task_id);
CREATE INDEX idx_images_bbox ON images USING GIST(bbox);

-- === 6.4 推理结果表 ===
CREATE TABLE inferences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    image_id UUID NOT NULL REFERENCES images(id) ON DELETE CASCADE,
    status VARCHAR(20) DEFAULT 'pending',
    progress FLOAT DEFAULT 0,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    error_message TEXT
);
CREATE INDEX idx_inferences_image ON inferences(image_id);

-- === 6.5 多边形表(版本化管理) ===
CREATE TABLE polygons (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    version INT NOT NULL DEFAULT 1,
    class_id INT NOT NULL CHECK (class_id BETWEEN 0 AND 8),
    confidence FLOAT,
    geometry GEOMETRY(MULTIPOLYGON, 4326) NOT NULL,
    source VARCHAR(20) DEFAULT 'ai' CHECK (source IN ('ai','manual')),
    modified_by UUID REFERENCES users(id),
    modified_at TIMESTAMPTZ DEFAULT NOW(),
    is_deleted BOOLEAN DEFAULT FALSE
);
CREATE INDEX idx_polygons_task_version ON polygons(task_id, version);
CREATE INDEX idx_polygons_geom ON polygons USING GIST(geometry);
CREATE INDEX idx_polygons_class ON polygons(class_id);

-- === 6.6 版本表(审计追溯) ===
CREATE TABLE versions (
    id SERIAL PRIMARY KEY,
    task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    version INT NOT NULL,
    change_type VARCHAR(20),
    changed_by UUID REFERENCES users(id),
    change_log TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(task_id, version)
);
CREATE INDEX idx_versions_task ON versions(task_id);
