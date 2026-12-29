package com.smartflow.backend.controller;

import com.smartflow.backend.dto.StartTrainingRequest;
import com.smartflow.backend.model.SimulationRun;
import com.smartflow.backend.service.AiService;
import com.smartflow.backend.service.SimulationService;
import com.smartflow.backend.service.TrainingService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * REST controller for DQN AI training and evaluation.
 *
 * <p>Endpoints:
 * <ul>
 *   <li>GET  /api/ai/status           – Current training status</li>
 *   <li>GET  /api/ai/training-history – Episode history</li>
 *   <li>POST /api/ai/train            – Start training</li>
 *   <li>POST /api/ai/stop-training    – Stop training</li>
 *   <li>POST /api/ai/evaluate         – Run evaluation episode & persist result</li>
 * </ul>
 */
@RestController
@RequestMapping("/api/ai")
@RequiredArgsConstructor
public class AIController {

    private final AiService aiService;
    private final TrainingService trainingService;
    private final SimulationService simulationService;

    @GetMapping("/status")
    public Map<String, Object> getStatus() {
        return aiService.getTrainingStatus();
    }

    @GetMapping("/training-history")
    public Map<String, Object> getTrainingHistory() {
        return trainingService.getHistory();
    }

    @PostMapping("/train")
    public ResponseEntity<Map<String, Object>> startTraining(
            @Valid @RequestBody StartTrainingRequest req) {
        Map<String, Object> result = aiService.startTraining(Map.of(
                "num_episodes", req.getNumEpisodes(),
                "max_steps_per_episode", req.getMaxStepsPerEpisode(),
                "demand", req.getDemand(),
                "seed", req.getSeed()
        ));
        return ResponseEntity.ok(result);
    }

    @PostMapping("/stop-training")
    public ResponseEntity<Map<String, Object>> stopTraining() {
        return ResponseEntity.ok(aiService.stopTraining());
    }

    @PostMapping("/evaluate")
    public ResponseEntity<Map<String, Object>> evaluate(
            @RequestParam(defaultValue = "dqn") String mode,
            @RequestParam(defaultValue = "medium") String demand,
            @RequestParam(defaultValue = "360") int maxSteps,
            @RequestParam(defaultValue = "42") int seed) {

        if (!"dqn".equals(mode) && !"fixed_time".equals(mode)) {
            throw new IllegalArgumentException("mode must be 'dqn' or 'fixed_time'");
        }
        if (!"low".equals(demand) && !"medium".equals(demand) && !"high".equals(demand)) {
            throw new IllegalArgumentException("demand must be 'low', 'medium', or 'high'");
        }
        if (maxSteps < 60 || maxSteps > 7200) {
            throw new IllegalArgumentException("maxSteps must be between 60 and 7200");
        }

        Map<String, Object> result = aiService.startEvaluation(Map.of(
                "mode", mode,
                "demand", demand,
                "max_steps", maxSteps,
                "seed", seed
        ));

        Map<String, Object> response = new LinkedHashMap<>();
        if (result != null) {
            response.putAll(result);
            if (result.get("summary") instanceof Map<?, ?> summaryObj) {
                @SuppressWarnings("unchecked")
                Map<String, Object> summary = (Map<String, Object>) summaryObj;
                SimulationRun saved = simulationService.recordEvaluationResult(
                        mode, demand, maxSteps, seed, summary);
                response.put("experiment", saved);
            }
        }
        return ResponseEntity.ok(response);
    }
}
