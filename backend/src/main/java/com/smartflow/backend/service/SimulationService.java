package com.smartflow.backend.service;

import com.smartflow.backend.dto.StartSimulationRequest;
import com.smartflow.backend.exception.AiServiceException;
import com.smartflow.backend.exception.ResourceNotFoundException;
import com.smartflow.backend.model.ScenarioIncident;
import com.smartflow.backend.model.SimulationRun;
import com.smartflow.backend.model.TrafficMetric;
import com.smartflow.backend.model.TrafficScenario;
import com.smartflow.backend.repository.ScenarioIncidentRepository;
import com.smartflow.backend.repository.SimulationRunRepository;
import com.smartflow.backend.repository.TrafficMetricRepository;
import com.smartflow.backend.repository.TrafficScenarioRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.http.HttpStatus;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDateTime;
import java.util.*;

/**
 * Service for managing simulation experiment records, traffic scenarios,
 * incidents, and periodic traffic metrics.
 */
@Service
@RequiredArgsConstructor
@Slf4j
public class SimulationService {

    private final SimulationRunRepository repository;
    private final TrafficMetricRepository metricRepository;
    private final TrafficScenarioRepository scenarioRepository;
    private final ScenarioIncidentRepository incidentRepository;
    private final AiService aiService;

    private static final Map<String, String[]> SCENARIO_LABELS = Map.of(
            "normal", new String[]{"Normal Traffic", "Standard traffic conditions with regular vehicle speeds and all lanes open."},
            "accident", new String[]{"Accident Situation", "Blocks a selected lane to simulate a stalled vehicle or minor crash."},
            "heavy_rain", new String[]{"Heavy Rain", "Reduces vehicle speeds and increases safe following distance on wet roads."},
            "waterlogging", new String[]{"Waterlogging / Flooding", "Restricts speed and capacity on a flooded road or lane."},
            "peak_hour", new String[]{"Peak-Hour Traffic", "Generates heavy, uneven rush-hour vehicle arrivals from different directions."},
            "road_construction", new String[]{"Road Construction / Lane Closure", "Closes a work-zone lane and reduces speed until reopened."}
    );

    @Scheduled(
            initialDelayString = "${smartflow.metrics.collection-initial-delay-ms:15000}",
            fixedDelayString = "${smartflow.metrics.collection-interval-seconds:5}000"
    )
    public void scheduledMetricsCollection() {
        try {
            collectSnapshotForActiveRun();
        } catch (Exception e) {
            log.debug("Periodic metrics collection skipped: {}", e.getMessage());
        }
    }

    @Transactional
    public void collectSnapshotForActiveRun() {
        List<SimulationRun> active = repository.findAll().stream()
                .filter(r -> "running".equals(r.getStatus()))
                .toList();
        if (active.isEmpty()) return;

        SimulationRun current = active.stream()
                .max(Comparator.comparing(SimulationRun::getId))
                .orElse(null);
        if (current == null) return;

        Map<String, Object> remoteStatus;
        try {
            remoteStatus = aiService.getSimulationStatus();
        } catch (Exception e) {
            log.debug("Skipping metric snapshot; AI service unreachable: {}", e.getMessage());
            return;
        }
        if (remoteStatus == null) return;

        String status = String.valueOf(remoteStatus.getOrDefault("status", "")).toLowerCase();
        persistMetricSnapshot(current, remoteStatus);
        syncScenarioAndIncident(current, remoteStatus);

        if ("completed".equals(status) || "stopped".equals(status) || "error".equals(status) || "idle".equals(status)) {
            finalizeRun(current, remoteStatus, status);
        } else if ("paused".equals(status)) {
            current.setStatus("paused");
            repository.save(current);
        } else if (remoteStatus.get("effective_mode") instanceof String em && !em.isBlank()) {
            current.setEffectiveMode(em);
            repository.save(current);
        }
    }

    @Transactional
    public void syncActiveRuns() {
        List<SimulationRun> active = repository.findAll().stream()
                .filter(r -> "running".equals(r.getStatus()) || "paused".equals(r.getStatus()))
                .toList();
        if (active.isEmpty()) return;

        Map<String, Object> remoteStatus;
        try {
            remoteStatus = aiService.getSimulationStatus();
        } catch (Exception e) {
            log.debug("Skipping active run sync; AI service unavailable: {}", e.getMessage());
            return;
        }
        if (remoteStatus == null) return;
        String status = String.valueOf(remoteStatus.getOrDefault("status", "")).toLowerCase();

        if ("completed".equals(status) || "stopped".equals(status) || "error".equals(status) || "idle".equals(status)) {
            for (SimulationRun run : active) {
                persistMetricSnapshot(run, remoteStatus);
                syncScenarioAndIncident(run, remoteStatus);
                finalizeRun(run, remoteStatus, status);
            }
        } else if ("running".equals(status) || "paused".equals(status)) {
            SimulationRun latest = active.stream()
                    .max(Comparator.comparing(SimulationRun::getId))
                    .orElse(null);
            if (latest != null) {
                syncScenarioAndIncident(latest, remoteStatus);
                boolean changed = false;
                if (!status.equals(latest.getStatus())) {
                    latest.setStatus(status);
                    changed = true;
                }
                if (remoteStatus.get("effective_mode") instanceof String em && !em.equals(latest.getEffectiveMode())) {
                    latest.setEffectiveMode(em);
                    changed = true;
                }
                if (changed) repository.save(latest);
            }
        }
    }

    /** Backwards-compatible overload for normal traffic starts. */
    @Transactional
    public SimulationRun createAndStart(
            String strategy, String controllerMode, String demand,
            int duration, int seed, boolean useGui
    ) {
        StartSimulationRequest req = new StartSimulationRequest();
        req.setStrategy(strategy);
        req.setControllerMode(controllerMode);
        req.setDemand(demand);
        req.setDuration(duration);
        req.setSeed(seed);
        req.setUseGui(useGui);
        return createAndStart(req);
    }

    /** Create a new experiment + scenario + optional incident record and start SUMO. */
    @Transactional
    public SimulationRun createAndStart(StartSimulationRequest req) {
        syncActiveRuns();

        boolean hasActive = repository.findAll().stream()
                .anyMatch(r -> "running".equals(r.getStatus()) || "paused".equals(r.getStatus()));
        if (hasActive) {
            throw new IllegalStateException("A simulation is already active. Stop or reset it before starting a new one.");
        }

        String scenarioType = req.getScenarioType() != null && !req.getScenarioType().isBlank()
                ? req.getScenarioType().toLowerCase() : "normal";
        String severity = req.getSeverity() != null && !req.getSeverity().isBlank()
                ? req.getSeverity().toLowerCase() : "medium";
        String target = req.getAffectedTarget();

        Map<String, Object> aiReq = new LinkedHashMap<>();
        aiReq.put("mode", req.getStrategy());
        aiReq.put("controller_mode", req.getControllerMode());
        aiReq.put("duration", req.getDuration());
        aiReq.put("demand", req.getDemand());
        aiReq.put("seed", req.getSeed());
        aiReq.put("use_gui", req.isUseGui());
        aiReq.put("scenario_type", scenarioType);
        if (target != null && !target.isBlank()) {
            aiReq.put("affected_target", target);
        }
        aiReq.put("severity", severity);
        aiReq.put("incident_start_s", req.getIncidentStartS());
        aiReq.put("incident_duration_s", req.getIncidentDurationS());
        aiReq.put("partial_closure", req.isPartialClosure());

        Map<String, Object> startResp = aiService.startSimulation(aiReq);

        String effectiveMode = startResp != null && startResp.get("effective_mode") instanceof String em
                ? em : req.getStrategy();
        String configSummary = String.format(
                "{\"scenario\":\"%s\",\"demand\":\"%s\",\"duration\":%d,\"severity\":\"%s\",\"target\":\"%s\",\"incidentStartS\":%d,\"incidentDurationS\":%d,\"partialClosure\":%s}",
                scenarioType, req.getDemand(), req.getDuration(), severity,
                target != null ? target : "", req.getIncidentStartS(), req.getIncidentDurationS(), req.isPartialClosure()
        );
        String initialIncStatus = ("normal".equals(scenarioType)) ? "inactive"
                : ("peak_hour".equals(scenarioType)) ? "active" : "scheduled";

        SimulationRun run = SimulationRun.builder()
                .experimentName(buildExperimentName(req.getStrategy(), scenarioType, req.getDemand(), req.getDuration()))
                .strategy(req.getStrategy())
                .effectiveMode(effectiveMode)
                .controllerMode(req.getControllerMode())
                .demand(req.getDemand())
                .scenarioType(scenarioType)
                .severity(severity)
                .affectedTarget(target)
                .incidentStatus(initialIncStatus)
                .scenarioConfig(configSummary)
                .durationSeconds(req.getDuration())
                .seed(req.getSeed())
                .status("running")
                .build();
        run = repository.save(run);

        String[] scMeta = SCENARIO_LABELS.getOrDefault(scenarioType, SCENARIO_LABELS.get("normal"));
        TrafficScenario scenarioRecord = TrafficScenario.builder()
                .experiment(run)
                .scenarioName(scMeta[0])
                .scenarioType(scenarioType)
                .description(scMeta[1])
                .configuration(configSummary)
                .status("running")
                .build();
        scenarioRepository.save(scenarioRecord);

        if (Set.of("accident", "heavy_rain", "waterlogging", "road_construction").contains(scenarioType)) {
            ScenarioIncident incident = ScenarioIncident.builder()
                    .experiment(run)
                    .incidentType(scenarioType)
                    .affectedTarget(target != null && !target.isBlank() ? target : defaultTarget(scenarioType))
                    .severity(severity)
                    .incidentStatus(req.getIncidentStartS() == 0 ? "active" : "scheduled")
                    .statusMessage(scMeta[0] + " configured")
                    .build();
            incidentRepository.save(incident);
        }

        log.info("Created simulation run #{} (strategy={}, scenario={}, effective={})",
                run.getId(), req.getStrategy(), scenarioType, effectiveMode);
        return run;
    }

    /** Manually activate the incident on a running/paused simulation. */
    @Transactional
    public Map<String, Object> activateIncident(Long id) {
        SimulationRun run = getOrThrow(id);
        Map<String, Object> resp = aiService.activateScenarioIncident();
        syncScenarioFromPayload(run, resp);
        return resp;
    }

    /** Manually clear the incident on a running/paused simulation and restore lanes. */
    @Transactional
    public Map<String, Object> clearIncident(Long id) {
        SimulationRun run = getOrThrow(id);
        Map<String, Object> resp = aiService.clearScenarioIncident();
        syncScenarioFromPayload(run, resp);
        return resp;
    }

    @Transactional
    public SimulationRun recordEvaluationResult(
            String strategy, String demand, int duration, int seed, Map<String, Object> summary
    ) {
        String effectiveMode = summary != null && summary.get("effective_mode") instanceof String em
                ? em : strategy;
        String scenarioType = summary != null && summary.get("scenario_type") instanceof String st
                ? st : "normal";

        SimulationRun run = SimulationRun.builder()
                .experimentName(buildExperimentName(strategy, scenarioType, demand, duration))
                .strategy(strategy)
                .effectiveMode(effectiveMode)
                .controllerMode("evaluation")
                .demand(demand)
                .scenarioType(scenarioType)
                .durationSeconds(duration)
                .seed(seed)
                .status("completed")
                .endedAt(LocalDateTime.now())
                .build();
        updateMetricsFromSummary(run, summary);
        run = repository.save(run);
        return run;
    }

    @Transactional
    public void pause(Long id) {
        SimulationRun run = getOrThrow(id);
        validateStatus(run.getStatus(), "running", "pause");
        aiService.pauseSimulation();
        run.setStatus("paused");
        repository.save(run);
    }

    @Transactional
    public void resume(Long id) {
        SimulationRun run = getOrThrow(id);
        validateStatus(run.getStatus(), "paused", "resume");
        aiService.resumeSimulation();
        run.setStatus("running");
        repository.save(run);
    }

    @Transactional
    public SimulationRun stop(Long id) {
        SimulationRun run = getOrThrow(id);
        if (!"running".equals(run.getStatus()) && !"paused".equals(run.getStatus())) {
            throw new IllegalStateException("Cannot stop simulation in state: " + run.getStatus());
        }

        Map<String, Object> stopResp = null;
        try {
            stopResp = aiService.stopSimulation();
        } catch (AiServiceException e) {
            if (e.getStatus() == HttpStatus.CONFLICT) {
                log.info("Simulation #{} already ended on AI service; syncing metrics.", id);
            } else {
                throw e;
            }
        }

        if (stopResp != null && stopResp.get("summary") instanceof Map<?, ?> s) {
            @SuppressWarnings("unchecked")
            Map<String, Object> summaryMap = (Map<String, Object>) s;
            updateMetricsFromSummary(run, summaryMap);
        }

        try {
            Map<String, Object> statusMap = aiService.getSimulationStatus();
            persistMetricSnapshot(run, statusMap);
            syncScenarioAndIncident(run, statusMap);
            applyRemoteSnapshot(run, statusMap);
            String remoteStatus = statusMap != null
                    ? String.valueOf(statusMap.getOrDefault("status", "")).toLowerCase()
                    : "";
            if ("completed".equals(remoteStatus)) {
                run.setStatus("completed");
            } else if ("error".equals(remoteStatus)) {
                run.setStatus("error");
                Object err = statusMap.get("error");
                if (err != null) run.setErrorMessage(String.valueOf(err));
            } else {
                run.setStatus("stopped");
            }
        } catch (Exception e) {
            log.warn("Could not fetch final status for run #{}: {}", id, e.getMessage());
            run.setStatus("stopped");
        }

        LocalDateTime now = LocalDateTime.now();
        run.setEndedAt(now);
        closeScenarioRecord(run.getId(), run.getStatus(), now);
        return repository.save(run);
    }

    @Transactional
    public void reset(Long id) {
        SimulationRun run = getOrThrow(id);
        aiService.resetSimulation();
        if ("running".equals(run.getStatus()) || "paused".equals(run.getStatus())) {
            LocalDateTime now = LocalDateTime.now();
            run.setStatus("stopped");
            run.setEndedAt(now);
            closeScenarioRecord(run.getId(), "stopped", now);
            repository.save(run);
        }
    }

    @Transactional
    public void resetActive() {
        aiService.resetSimulation();
        LocalDateTime now = LocalDateTime.now();
        List<SimulationRun> active = repository.findAll().stream()
                .filter(r -> "running".equals(r.getStatus()) || "paused".equals(r.getStatus()))
                .toList();
        for (SimulationRun run : active) {
            run.setStatus("stopped");
            run.setEndedAt(now);
            closeScenarioRecord(run.getId(), "stopped", now);
            repository.save(run);
        }
    }

    public Map<String, Object> getMetrics(Long id) {
        getOrThrow(id);
        syncActiveRuns();
        return aiService.getSimulationMetrics();
    }

    public List<TrafficMetric> getMetricHistory(Long experimentId) {
        getOrThrow(experimentId);
        return metricRepository.findByExperiment_IdOrderBySimulationTimestampAsc(experimentId);
    }

    public List<TrafficScenario> getScenarioHistory() {
        return scenarioRepository.findAllByOrderByStartTimeDesc();
    }

    public List<ScenarioIncident> getAllIncidents() {
        return incidentRepository.findAllByOrderByStartTimeDesc();
    }

    public List<ScenarioIncident> getIncidentsByExperiment(Long experimentId) {
        getOrThrow(experimentId);
        return incidentRepository.findByExperiment_IdOrderByStartTimeAsc(experimentId);
    }

    public List<SimulationRun> getAll() {
        syncActiveRuns();
        return repository.findAll();
    }

    public SimulationRun getById(Long id) {
        return getOrThrow(id);
    }

    public List<SimulationRun> getRecent(int limit) {
        return repository.findRecentRuns(limit);
    }

    public List<SimulationRun> getCompleted() {
        syncActiveRuns();
        return repository.findCompletedRuns();
    }

    // ─── Private Helpers ──────────────────────────────────────────────────────

    private String defaultTarget(String scenarioType) {
        return switch (scenarioType) {
            case "accident" -> "north_in_0";
            case "waterlogging" -> "west_in_0";
            case "road_construction" -> "east_in_0";
            case "heavy_rain" -> "all_roads";
            case "peak_hour" -> "north_south_corridor";
            default -> "";
        };
    }

    private String buildExperimentName(String strategy, String scenarioType, String demand, int duration) {
        String label = "dqn".equalsIgnoreCase(strategy) ? "SmartFlow AI (DQN)" : "Fixed-Time";
        String scName = SCENARIO_LABELS.getOrDefault(scenarioType, SCENARIO_LABELS.get("normal"))[0];
        String d = demand != null && !demand.isBlank()
                ? Character.toUpperCase(demand.charAt(0)) + demand.substring(1).toLowerCase()
                : "Medium";
        return String.format("%s – %s (%s, %ds)", label, scName, d, duration);
    }

    private SimulationRun getOrThrow(Long id) {
        return repository.findById(id)
                .orElseThrow(() -> new ResourceNotFoundException("SimulationRun", id));
    }

    private void validateStatus(String current, String required, String operation) {
        if (!required.equals(current)) {
            throw new IllegalStateException("Cannot " + operation + " simulation in state: " + current);
        }
    }

    private void closeScenarioRecord(Long experimentId, String finalStatus, LocalDateTime endTime) {
        scenarioRepository.findFirstByExperiment_IdOrderByIdDesc(experimentId).ifPresent(sc -> {
            if (sc.getEndTime() == null) {
                sc.setEndTime(endTime);
                sc.setStatus(finalStatus);
                scenarioRepository.save(sc);
            }
        });
    }

    private void syncScenarioFromPayload(SimulationRun run, Map<String, Object> resp) {
        if (resp != null && resp.get("scenario") instanceof Map<?, ?> s) {
            @SuppressWarnings("unchecked")
            Map<String, Object> scMap = (Map<String, Object>) s;
            updateIncidentFromMap(run, scMap);
        }
    }

    @SuppressWarnings("unchecked")
    private void syncScenarioAndIncident(SimulationRun run, Map<String, Object> statusMap) {
        if (statusMap == null || !(statusMap.get("scenario") instanceof Map<?, ?> s)) return;
        updateIncidentFromMap(run, (Map<String, Object>) s);
    }

    private void updateIncidentFromMap(SimulationRun run, Map<String, Object> scMap) {
        String incStatus = scMap.get("incident_status") instanceof String is ? is : null;
        String msg = scMap.get("status_message") instanceof String sm ? sm : null;
        String target = scMap.get("affected_target") instanceof String t ? t : null;

        if (incStatus != null && !incStatus.equals(run.getIncidentStatus())) {
            run.setIncidentStatus(incStatus);
            if (target != null && !target.isBlank()) run.setAffectedTarget(target);
            repository.save(run);
        }

        incidentRepository.findFirstByExperiment_IdOrderByIdDesc(run.getId()).ifPresent(inc -> {
            boolean changed = false;
            if (incStatus != null && !incStatus.equals(inc.getIncidentStatus())) {
                inc.setIncidentStatus(incStatus);
                if ("cleared".equals(incStatus) && inc.getEndTime() == null) {
                    inc.setEndTime(LocalDateTime.now());
                }
                changed = true;
            }
            if (msg != null && !msg.equals(inc.getStatusMessage())) {
                inc.setStatusMessage(msg);
                changed = true;
            }
            if (changed) incidentRepository.save(inc);
        });
    }

    private void finalizeRun(SimulationRun run, Map<String, Object> remoteStatus, String remoteStatusStr) {
        applyRemoteSnapshot(run, remoteStatus);
        if ("error".equals(remoteStatusStr)) {
            run.setStatus("error");
            Object err = remoteStatus.get("error");
            if (err != null) run.setErrorMessage(String.valueOf(err));
        } else if ("completed".equals(remoteStatusStr)) {
            run.setStatus("completed");
        } else {
            run.setStatus("stopped");
        }
        LocalDateTime now = LocalDateTime.now();
        run.setEndedAt(now);
        closeScenarioRecord(run.getId(), run.getStatus(), now);
        repository.save(run);
        log.info("Synced run #{} to terminal status '{}'", run.getId(), run.getStatus());
    }

    @SuppressWarnings("unchecked")
    private void persistMetricSnapshot(SimulationRun run, Map<String, Object> statusMap) {
        if (run == null || run.getId() == null || statusMap == null) return;
        Optional<Double> simTimeOpt = getDouble(statusMap, "sim_time");
        if (simTimeOpt.isEmpty() || simTimeOpt.get() <= 0.0) return;
        double simTs = simTimeOpt.get();

        if (metricRepository.existsByExperiment_IdAndSimulationTimestamp(run.getId(), simTs)) return;

        Map<String, Object> metrics = statusMap.get("metrics") instanceof Map<?, ?> m ? (Map<String, Object>) m : Map.of();
        Map<String, Object> tl = statusMap.get("traffic_light") instanceof Map<?, ?> t ? (Map<String, Object>) t : Map.of();

        Integer totalVeh = metrics.get("total_vehicles") instanceof Number n ? n.intValue() : null;
        Integer phase = tl.get("current_phase") instanceof Number n ? n.intValue() : null;

        TrafficMetric snapshot = TrafficMetric.builder()
                .experiment(run)
                .simulationTimestamp(simTs)
                .totalVehicleCount(totalVeh)
                .averageWaitingTime(getDouble(metrics, "avg_waiting_time").orElse(null))
                .averageQueueLength(getDouble(metrics, "avg_queue_length").orElse(null))
                .averageTravelTime(getDouble(metrics, "avg_travel_time").orElse(null))
                .vehicleThroughput(getDouble(metrics, "throughput_vph")
                        .or(() -> getDouble(metrics, "throughput")).orElse(null))
                .trafficDensity(getDouble(metrics, "traffic_density").orElse(null))
                .signalPhase(phase)
                .controllerType(run.getControllerType())
                .scenarioType(run.getScenarioType() != null ? run.getScenarioType() : "normal")
                .build();

        try {
            metricRepository.save(snapshot);
        } catch (Exception e) {
            log.debug("Skipped duplicate metric snapshot for run #{} at t={}: {}", run.getId(), simTs, e.getMessage());
        }
    }

    @SuppressWarnings("unchecked")
    private void applyRemoteSnapshot(SimulationRun run, Map<String, Object> statusMap) {
        if (statusMap == null) return;
        if (statusMap.get("effective_mode") instanceof String em && !em.isBlank()) {
            run.setEffectiveMode(em);
        }
        if (statusMap.get("last_summary") instanceof Map<?, ?> s) {
            updateMetricsFromSummary(run, (Map<String, Object>) s);
            return;
        }
        getDouble(statusMap, "sim_time").ifPresent(run::setSimTimeSeconds);
        if (statusMap.get("metrics") instanceof Map<?, ?> m) {
            updateMetrics(run, (Map<String, Object>) m);
        }
    }

    private void updateMetricsFromSummary(SimulationRun run, Map<String, Object> summary) {
        if (summary == null) return;
        getDouble(summary, "sim_time").ifPresent(run::setSimTimeSeconds);
        if (run.getSimTimeSeconds() == null) getDouble(summary, "total_steps").ifPresent(run::setSimTimeSeconds);
        getDouble(summary, "avg_waiting_time").ifPresent(run::setAvgWaitingTime);
        getDouble(summary, "avg_queue_length").ifPresent(run::setAvgQueueLength);
        getDouble(summary, "avg_travel_time").ifPresent(run::setAvgTravelTime);
        getDouble(summary, "traffic_density").ifPresent(run::setTrafficDensity);
        getDouble(summary, "total_waiting_time").ifPresent(run::setTotalWaitingTime);
        getDouble(summary, "total_reward").ifPresent(run::setTotalReward);
        getDouble(summary, "throughput_vph").ifPresent(run::setThroughputVph);
        if (summary.get("effective_mode") instanceof String em && !em.isBlank()) run.setEffectiveMode(em);
        if (summary.get("scenario_type") instanceof String st && !st.isBlank()) run.setScenarioType(st);
        if (summary.get("completed_trips") instanceof Number n) run.setCompletedTrips(n.intValue());
        if (summary.get("teleports") instanceof Number n) run.setTeleports(n.intValue());
        if (summary.get("collisions") instanceof Number n) run.setCollisions(n.intValue());
    }

    private void updateMetrics(SimulationRun run, Map<String, Object> metrics) {
        if (metrics == null) return;
        getDouble(metrics, "sim_time").ifPresent(run::setSimTimeSeconds);
        getDouble(metrics, "avg_waiting_time").ifPresent(run::setAvgWaitingTime);
        getDouble(metrics, "avg_queue_length").ifPresent(run::setAvgQueueLength);
        getDouble(metrics, "avg_travel_time").ifPresent(run::setAvgTravelTime);
        getDouble(metrics, "traffic_density").ifPresent(run::setTrafficDensity);
        getDouble(metrics, "total_waiting_time").ifPresent(run::setTotalWaitingTime);
        getDouble(metrics, "throughput_vph")
                .or(() -> getDouble(metrics, "throughput"))
                .ifPresent(run::setThroughputVph);
        if (metrics.get("completed_trips") instanceof Number n) run.setCompletedTrips(n.intValue());
        else if (metrics.get("total_vehicles") instanceof Number n) run.setCompletedTrips(n.intValue());
        if (metrics.get("teleports") instanceof Number n) run.setTeleports(n.intValue());
        if (metrics.get("collisions") instanceof Number n) run.setCollisions(n.intValue());
    }

    private Optional<Double> getDouble(Map<String, Object> map, String key) {
        Object val = map.get(key);
        if (val instanceof Number n) return Optional.of(n.doubleValue());
        return Optional.empty();
    }
}
