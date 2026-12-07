package com.lailcs.config;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import javax.sql.DataSource;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.Statement;

/**
 * 空库自举：容器起来时如果 <code>users</code> 表不存在，就把 <code>db/01-tables.sql</code> 与
 * <code>db/02-procedures.sql</code> 整份执行一遍（这两份文件是唯一的 DDL 源，由 Maven 在打包时
 * 从仓库根 <code>db/</code> 复制进 jar 的 <code>db/</code> 目录）。
 *
 * <p>为什么直接用 {@link Statement#execute(String)} 执行整份文件，而不是按分号切分：
 * 存储过程体是 <code>$$ ... $$</code> 美元引用的，里面全是分号，按分号切会把函数切断；
 * PostgreSQL 的简单查询协议本来就支持一次发送多条语句，所以整份发过去最安全
 * （和 <code>psql -f</code> 的行为一致）。
 *
 * <p>幂等性：只在 users 表缺失时执行；已建库的部署完全不受影响。想强制重建表时删卷即可，
 * 或者显式设置 <code>app.auto-init-db=false</code> 关掉本逻辑、改用 psql 手工灌。
 */
@Component
@ConditionalOnProperty(name = "app.auto-init-db", havingValue = "true", matchIfMissing = true)
@Order(Ordered.HIGHEST_PRECEDENCE)
public class DbInitializer implements ApplicationRunner {

    private static final Logger log = LoggerFactory.getLogger(DbInitializer.class);
    private static final String[] SCRIPTS = {"db/01-tables.sql", "db/02-procedures.sql"};

    private final DataSource dataSource;
    private final JdbcTemplate jdbc;

    public DbInitializer(DataSource dataSource, JdbcTemplate jdbc) {
        this.dataSource = dataSource;
        this.jdbc = jdbc;
    }

    @Override
    public void run(ApplicationArguments args) {
        if (schemaReady()) {
            return;
        }
        log.info("users 表不存在，执行建表脚本（db/01-tables.sql + db/02-procedures.sql）");
        for (String script : SCRIPTS) {
            runScript(script);
        }
        if (!schemaReady()) {
            throw new IllegalStateException("建表脚本执行后仍找不到 users 表，请检查 jar 内 db/ 资源是否打包");
        }
        log.info("建表完成：7 张表 + 4 个函数");
    }

    private boolean schemaReady() {
        try {
            Integer n = jdbc.queryForObject(
                    "SELECT count(*) FROM information_schema.tables "
                            + "WHERE table_schema = 'public' AND table_name = 'users'", Integer.class);
            return n != null && n > 0;
        } catch (Exception e) {
            // 数据库还没就绪：交给后面重试的容器重启策略 / compose depends_on healthy
            log.warn("检查库结构失败（数据库可能还没就绪）: {}", e.getMessage());
            return false;
        }
    }

    private void runScript(String classpath) {
        ClassPathResource resource = new ClassPathResource(classpath);
        if (!resource.exists()) {
            throw new IllegalStateException("classpath 缺少 " + classpath + "，Maven 打包时应从仓库根 db/ 复制进来");
        }
        try (InputStream in = resource.getInputStream();
             Connection conn = dataSource.getConnection();
             Statement st = conn.createStatement()) {
            String sql = new String(in.readAllBytes(), StandardCharsets.UTF_8);
            st.execute(sql);
            log.info("已执行 {}", classpath);
        } catch (Exception e) {
            throw new IllegalStateException("执行 " + classpath + " 失败: " + e.getMessage(), e);
        }
    }
}
