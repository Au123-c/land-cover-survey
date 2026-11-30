-- 首次部署自动执行(docker-entrypoint-initdb.d,负责人 D)
-- 注意:此文件执行时六张表尚未创建——表由 alembic 迁移创建(start.sh 先后顺序已保证),
--       种子 admin 用户也在迁移内生成(见 0001_initial.py 尾部,账号 admin/admin123,首次登录后改密)。
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 可选只读角色(课设未使用,如需启用请在建表后手动执行注释中的 GRANT):
CREATE ROLE lailcs_readonly;
GRANT CONNECT ON DATABASE lailcs TO lailcs_readonly;
GRANT USAGE ON SCHEMA public TO lailcs_readonly;
-- GRANT SELECT ON ALL TABLES IN SCHEMA public TO lailcs_readonly;
