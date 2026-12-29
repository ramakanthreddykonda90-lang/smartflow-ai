package com.smartflow.backend.config;

import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;
import org.springframework.context.event.EventListener;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.springframework.scheduling.annotation.Async;

import javax.sql.DataSource;
import java.sql.Connection;

/**
 * Ensures MySQL 8 tables exist non-destructively AFTER the HTTP port is already open.
 *
 * <p>Running DDL in a background listener after {@link ApplicationReadyEvent} prevents
 * slow or unconfigured remote MySQL connections from blocking Render's port scan.
 */
@Configuration
@Profile("mysql & !test")
@RequiredArgsConstructor
@Slf4j
public class MySqlSchemaInitializer {

    private final DataSource dataSource;

    @Async
    @EventListener(ApplicationReadyEvent.class)
    public void ensureSchemaAfterStartup() {
        try (Connection conn = dataSource.getConnection()) {
            ResourceDatabasePopulator populator = new ResourceDatabasePopulator(
                    false,
                    true,
                    "UTF-8",
                    new ClassPathResource("db/mysql-schema.sql")
            );
            populator.populate(conn);
            log.info("External MySQL 8 schema verified/initialized cleanly.");
        } catch (Exception e) {
            log.warn(
                    "MySQL schema check deferred — database not reachable yet ({}). HTTP server remains UP on configured port; check /api/health and Render DB environment variables.",
                    e.getMessage()
            );
        }
    }
}
