-- 首次部署自动执行(docker-entrypoint-initdb.d,负责人 D)
-- 注意:此文件执行时六张表尚未创建(users INSERT 在 alembic 迁移后补跑,见 start.sh)
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE ROLE lailcs_readonly;
GRANT CONNECT ON DATABASE lailcs TO lailcs_readonly;
GRANT USAGE ON SCHEMA public TO lailcs_readonly;
-- 表创建后执行:
-- GRANT SELECT ON ALL TABLES IN SCHEMA public TO lailcs_readonly;
