package com.smartflow.backend.controller;

import com.smartflow.backend.dto.StartSimulationRequest;
import com.smartflow.backend.model.SimulationRun;
import com.smartflow.backend.model.TrafficMetric;
import com.smartflow.backend.service.AiService;
import com.smartflow.backend.service.SimulationService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

/**
 * REST controller for simulation management.
 *
 * <p>Endpoints:
 * <ul>
 *   <li>GET  /api/simulations          – List all simulation runs</li>
 *   <li>GET  /api/simulations/{id}     – Get simulation by ID</li>
 *   <li>POST /api/simulations          – Start a new simulation</li>
 *   <li>POST /api/simulations/{id}/pause   – Pause running simulation</li>
 *   <li>POST /api/simulations/{id}/resume  – Resume paused simulation</li>
 *   <li>POST /api/simulations/{id}/stop    – Stop and save simulation</li>
 *   <li>POST /api/simulations/{id}/reset   – Reset to idle</li>
 *   <li>GET  /api/simulations/{id}/metrics – Live metrics</li>
 *   <li>GET  /api/simulations/status       – Current Python service status</li>
 * </ul>
 */
@RestController
@RequestMapping("/api/simulations")
@RequiredArgsConstructor
public class SimulationController {

    private final SimulationService simulationService;
    private final AiService aiService;

    @GetMapping
    public List<SimulationRun> listAll() {
        return simulationService.getAll();
    }

    @GetMapping("/{id}")
    public SimulationRun getById(@PathVariable Long id) {
        return simulationService.getById(id);
    }

    @PostMapping
    public ResponseEntity<SimulationRun> start(@Valid @RequestBody StartSimulationRequest req) {
        SimulationRun run = simulationService.createAndStart(req);
        return ResponseEntity.status(HttpStatus.CREATED).body(run);
    }

    @PostMapping("/{id}/incident/activate")
    public Map<String, Object> activateIncident(@PathVariable Long id) {
        return simulationService.activateIncident(id);
    }

    @PostMapping("/{id}/incident/clear")
    public Map<String, Object> clearIncident(@PathVariable Long id) {
        return simulationService.clearIncident(id);
    }

    @PostMapping("/{id}/pause")
    public ResponseEntity<Void> pause(@PathVariable Long id) {
        simulationService.pause(id);
        return ResponseEntity.ok().build();
    }

    @PostMapping("/{id}/resume")
    public ResponseEntity<Void> resume(@PathVariable Long id) {
        simulationService.resume(id);
        return ResponseEntity.ok().build();
    }

    @PostMapping("/{id}/stop")
    public SimulationRun stop(@PathVariable Long id) {
        return simulationService.stop(id);
    }

    @PostMapping("/{id}/reset")
    public ResponseEntity<Void> reset(@PathVariable Long id) {
        simulationService.reset(id);
        return ResponseEntity.ok().build();
    }

    @PostMapping("/reset")
    public ResponseEntity<Void> resetActive() {
        simulationService.resetActive();
        return ResponseEntity.ok().build();
    }

    @GetMapping("/{id}/metrics")
    public Map<String, Object> getMetrics(@PathVariable Long id) {
        return simulationService.getMetrics(id);
    }

    @GetMapping("/{id}/metrics/history")
    public List<TrafficMetric> getMetricHistory(@PathVariable Long id) {
        return simulationService.getMetricHistory(id);
    }

    @GetMapping("/status")
    public Map<String, Object> getStatus() {
        simulationService.syncActiveRuns();
        return aiService.getSimulationStatus();
    }
}
