package com.smartflow.backend.controller;

import com.smartflow.backend.service.AiService;
import lombok.RequiredArgsConstructor;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

import javax.sql.DataSource;
import java.sql.Connection;
import java.sql.DatabaseMetaData;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Lightweight health and Render liveness endpoints with zero JPA repository dependencies.
 * Ensures GET /api/health/live responds HTTP 200 immediately once the HTTP server binds its port.
 */
@RestController
@RequiredArgsConstructor
public class HealthController {

    private final AiService aiService;
    private final DataSource dataSource;

    @Value("${server.port:10000}")
    private String configuredPort = "10000";

    @GetMapping("/api/health/live")
    public Map<String, Object> liveness() {
        return Map.of(
                "status", "up",
                "service", "SmartFlow AI Backend",
                "port", configuredPort != null ? configuredPort : "10000",
                "timestamp", Instant.now().toString()
        );
    }

    @GetMapping("/api/health")
    public ResponseEntity<Map<String, Object>> health() {
        Map<String, Object> dbHealth = checkDatabase();
        boolean dbOk = Boolean.TRUE.equals(dbHealth.get("reachable"));

        boolean aiOk = false;
        String aiStatusStr = "unavailable";
        try {
            Map<String, Object> aiHealth = aiService.getHealth();
            if (aiHealth != null) {
                aiStatusStr = String.valueOf(aiHealth.getOrDefault("status", "unknown"));
                aiOk = "ok".equalsIgnoreCase(aiStatusStr);
            }
        } catch (Exception ignored) {
            aiStatusStr = "unavailable";
        }

        Map<String, Object> body = new LinkedHashMap<>();
        body.put("status", dbOk ? (aiOk ? "ok" : "degraded") : "error");
        body.put("service", "SmartFlow AI Backend");
        body.put("version", "1.0.0");
        body.put("port", configuredPort != null ? configuredPort : "10000");
        body.put("database", dbHealth);
        body.put("aiServiceStatus", aiStatusStr);
        body.put("timestamp", Instant.now().toString());

        HttpStatus httpStatus = dbOk ? HttpStatus.OK : HttpStatus.SERVICE_UNAVAILABLE;
        return ResponseEntity.status(httpStatus).body(body);
    }

    public Map<String, Object> checkDatabase() {
        Map<String, Object> db = new LinkedHashMap<>();
        try (Connection conn = dataSource.getConnection()) {
            boolean valid = conn.isValid(2);
            DatabaseMetaData meta = conn.getMetaData();
            db.put("reachable", valid);
            db.put("status", valid ? "ok" : "error");
            db.put("product", meta.getDatabaseProductName());
            db.put("version", meta.getDatabaseProductVersion());
        } catch (Exception e) {
            db.put("reachable", false);
            db.put("status", "error");
            db.put("error", e.getMessage());
        }
        return db;
    }
}
