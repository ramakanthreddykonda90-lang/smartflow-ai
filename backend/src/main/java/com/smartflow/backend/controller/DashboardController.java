package com.smartflow.backend.controller;

import com.smartflow.backend.model.ScenarioIncident;
import com.smartflow.backend.model.SimulationRun;
import com.smartflow.backend.model.TrafficMetric;
import com.smartflow.backend.model.TrafficScenario;
import com.smartflow.backend.service.AiService;
import com.smartflow.backend.service.SimulationService;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import javax.sql.DataSource;
import java.sql.Connection;
import java.sql.DatabaseMetaData;
import java.util.*;

/**
 * Dashboard summary and experiment endpoints.
 *
 * <p>Endpoints:
 * <ul>
 *   <li>GET /api/health                          – Backend + dependency health</li>
 *   <li>GET /api/dashboard/summary               – Overview metrics</li>
 *   <li>GET /api/experiments                     – All completed experiments</li>
 *   <li>GET /api/experiments/{id}                – Single experiment detail</li>
 *   <li>GET /api/experiments/compare             – Compare two runs</li>
 *   <li>GET /api/system/status                   – All service health</li>
 * </ul>
 */
@RestController
@RequiredArgsConstructor
public class DashboardController {

    private final SimulationService simulationService;
    private final AiService aiService;
    private final DataSource dataSource;

    @GetMapping("/api/health/live")
    public Map<String, Object> liveness() {
        return Map.of(
                "status", "up",
                "service", "SmartFlow AI Backend",
                "timestamp", java.time.Instant.now().toString()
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
        body.put("database", dbHealth);
        body.put("aiServiceStatus", aiStatusStr);
        body.put("timestamp", java.time.Instant.now().toString());

        HttpStatus httpStatus = dbOk ? HttpStatus.OK : HttpStatus.SERVICE_UNAVAILABLE;
        return ResponseEntity.status(httpStatus).body(body);
    }

    @GetMapping("/api/dashboard/summary")
    public Map<String, Object> summary() {
        simulationService.syncActiveRuns();
        List<SimulationRun> recent = simulationService.getRecent(5);
        List<SimulationRun> completed = simulationService.getCompleted();

        OptionalDouble avgWait = completed.stream()
                .filter(r -> r.getAvgWaitingTime() != null)
                .mapToDouble(SimulationRun::getAvgWaitingTime)
                .average();

        OptionalDouble avgQueue = completed.stream()
                .filter(r -> r.getAvgQueueLength() != null)
                .mapToDouble(SimulationRun::getAvgQueueLength)
                .average();

        OptionalDouble avgTravel = completed.stream()
                .filter(r -> r.getAvgTravelTime() != null && r.getAvgTravelTime() > 0)
                .mapToDouble(SimulationRun::getAvgTravelTime)
                .average();

        OptionalDouble avgThroughput = completed.stream()
                .filter(r -> r.getThroughputVph() != null)
                .mapToDouble(SimulationRun::getThroughputVph)
                .average();

        int totalVehicles = completed.stream()
                .filter(r -> r.getCompletedTrips() != null)
                .mapToInt(SimulationRun::getCompletedTrips)
                .sum();

        // Compute real AI improvement vs Fixed-Time if both exist
        Double aiImprovementPct = computeAverageWaitImprovement(completed);

        // Get live status from Python service
        Map<String, Object> liveStatus = new LinkedHashMap<>();
        try {
            Map<String, Object> fetched = aiService.getSimulationStatus();
            if (fetched != null) liveStatus.putAll(fetched);
        } catch (Exception e) {
            liveStatus.put("status", "unavailable");
            liveStatus.put("error", e.getMessage());
        }

        Map<String, Object> trainingStatus = new LinkedHashMap<>();
        try {
            Map<String, Object> fetched = aiService.getTrainingStatus();
            if (fetched != null) trainingStatus.putAll(fetched);
        } catch (Exception e) {
            trainingStatus.put("status", "unavailable");
            trainingStatus.put("error", e.getMessage());
        }

        Map<String, Object> response = new LinkedHashMap<>();
        response.put("totalVehiclesProcessed", totalVehicles);
        response.put("averageWaitingTime", round2(avgWait.orElse(0.0)));
        response.put("averageQueueLength", round2(avgQueue.orElse(0.0)));
        response.put("averageTravelTime", round2(avgTravel.orElse(0.0)));
        response.put("averageThroughputVph", round2(avgThroughput.orElse(0.0)));
        response.put("completedSimulations", completed.size());
        response.put("aiImprovementPct", aiImprovementPct);
        response.put("hasComparisonData", aiImprovementPct != null);
        response.put("recentSimulations", recent);
        response.put("simulationStatus", liveStatus);
        response.put("aiStatus", trainingStatus);
        return response;
    }

    @GetMapping("/api/experiments")
    public List<SimulationRun> getExperiments() {
        return simulationService.getCompleted();
    }

    @GetMapping("/api/experiments/{id}")
    public SimulationRun getExperiment(@PathVariable Long id) {
        return simulationService.getById(id);
    }

    @GetMapping("/api/experiments/{id}/metrics")
    public List<TrafficMetric> getExperimentMetrics(@PathVariable Long id) {
        return simulationService.getMetricHistory(id);
    }

    @GetMapping("/api/experiments/{id}/incidents")
    public List<ScenarioIncident> getExperimentIncidents(@PathVariable Long id) {
        return simulationService.getIncidentsByExperiment(id);
    }

    @GetMapping("/api/scenarios")
    public Map<String, Object> getScenarios() {
        return aiService.getScenarios();
    }

    @GetMapping("/api/scenarios/history")
    public List<TrafficScenario> getScenarioHistory() {
        return simulationService.getScenarioHistory();
    }

    @GetMapping("/api/incidents")
    public List<ScenarioIncident> getIncidents() {
        return simulationService.getAllIncidents();
    }

    @GetMapping("/api/experiments/compare")
    public Map<String, Object> compareExperiments(
            @RequestParam Long baselineId,
            @RequestParam Long aiId) {

        if (baselineId.equals(aiId)) {
            throw new IllegalArgumentException("baselineId and aiId must refer to two different experiment runs.");
        }

        SimulationRun baseline = simulationService.getById(baselineId);
        SimulationRun ai = simulationService.getById(aiId);

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("baseline", baseline);
        result.put("ai", ai);
        result.put("comparison", buildComparison(baseline, ai));
        return result;
    }

    @GetMapping("/api/system/status")
    public Map<String, Object> systemStatus() {
        Map<String, Object> result = new LinkedHashMap<>();

        Map<String, Object> dbHealth = checkDatabase();
        boolean dbOk = Boolean.TRUE.equals(dbHealth.get("reachable"));

        // Backend status
        Map<String, Object> backendInfo = new LinkedHashMap<>();
        backendInfo.put("status", dbOk ? "ok" : "degraded");
        backendInfo.put("port", 8080);
        backendInfo.put("javaVersion", System.getProperty("java.version"));
        result.put("backend", backendInfo);
        result.put("database", dbHealth);

        // Python AI service
        try {
            Map<String, Object> aiHealth = aiService.getHealth();
            result.put("aiService", aiHealth);
        } catch (Exception e) {
            Map<String, Object> down = new LinkedHashMap<>();
            down.put("status", "unavailable");
            down.put("error", e.getMessage());
            down.put("hint", "Run: uvicorn app.main:app --host 0.0.0.0 --port 8000");
            result.put("aiService", down);
        }

        result.put("timestamp", java.time.Instant.now().toString());
        return result;
    }

    // ─── Private Helpers ──────────────────────────────────────────────────────

    private Map<String, Object> checkDatabase() {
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

    private Double computeAverageWaitImprovement(List<SimulationRun> completed) {
        OptionalDouble baseAvg = completed.stream()
                .filter(r -> "fixed_time".equalsIgnoreCase(r.getStrategy()) && r.getAvgWaitingTime() != null)
                .mapToDouble(SimulationRun::getAvgWaitingTime)
                .average();
        OptionalDouble aiAvg = completed.stream()
                .filter(r -> "dqn".equalsIgnoreCase(r.getStrategy()) && r.getAvgWaitingTime() != null)
                .mapToDouble(SimulationRun::getAvgWaitingTime)
                .average();
        if (baseAvg.isEmpty() || aiAvg.isEmpty() || baseAvg.getAsDouble() == 0.0) {
            return null;
        }
        double pct = ((baseAvg.getAsDouble() - aiAvg.getAsDouble()) / Math.abs(baseAvg.getAsDouble())) * 100.0;
        return round2(pct);
    }

    private double round2(double v) {
        return Math.round(v * 100.0) / 100.0;
    }

    private Map<String, Object> buildComparison(SimulationRun baseline, SimulationRun ai) {
        Map<String, Object> comp = new LinkedHashMap<>();

        comp.put("avgWaitingTime", buildMetricComparison(
                "Average Waiting Time (s)", baseline.getAvgWaitingTime(), ai.getAvgWaitingTime(), true));
        comp.put("avgQueueLength", buildMetricComparison(
                "Average Queue Length (vehicles)", baseline.getAvgQueueLength(), ai.getAvgQueueLength(), true));
        comp.put("avgTravelTime", buildMetricComparison(
                "Average Travel Time (s)", baseline.getAvgTravelTime(), ai.getAvgTravelTime(), true));
        comp.put("throughput", buildMetricComparison(
                "Throughput (vph)", baseline.getThroughputVph(), ai.getThroughputVph(), false));
        comp.put("totalWaitingTime", buildMetricComparison(
                "Total Waiting Time (s)", baseline.getTotalWaitingTime(), ai.getTotalWaitingTime(), true));

        return comp;
    }

    /**
     * Build a single metric comparison with improvement percentage.
     *
     * @param lowerIsBetter If true, lower AI value means improvement.
     *                      Formula: ((baseline - ai) / baseline) * 100
     *                      If false (higher is better):
     *                      Formula: ((ai - baseline) / baseline) * 100
     */
    private Map<String, Object> buildMetricComparison(
            String name, Double baseline, Double ai, boolean lowerIsBetter) {

        Map<String, Object> m = new LinkedHashMap<>();
        m.put("name", name);
        m.put("baseline", baseline);
        m.put("ai", ai);
        m.put("lowerIsBetter", lowerIsBetter);

        if (baseline == null || ai == null) {
            m.put("improvementPct", null);
            m.put("improvementLabel", "N/A (data not available)");
        } else if (baseline == 0.0) {
            m.put("improvementPct", null);
            m.put("improvementLabel", "N/A (baseline is zero)");
        } else {
            double improvement;
            if (lowerIsBetter) {
                improvement = ((baseline - ai) / Math.abs(baseline)) * 100.0;
            } else {
                improvement = ((ai - baseline) / Math.abs(baseline)) * 100.0;
            }
            m.put("improvementPct", Math.round(improvement * 100.0) / 100.0);
            m.put("improvementLabel",
                    String.format("%.1f%% %s", Math.abs(improvement),
                            improvement >= 0 ? "improvement" : "degradation"));
        }

        return m;
    }
}
