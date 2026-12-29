package com.smartflow.backend.service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.smartflow.backend.exception.AiServiceException;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;

import java.util.Map;

/**
 * Service for communicating with the Python AI service (FastAPI).
 *
 * <p>All REST calls to the Python service go through this class.
 * Exceptions from the HTTP client are translated to {@link AiServiceException}
 * while preserving upstream HTTP status codes and FastAPI error details.
 */
@Service
@Slf4j
public class AiService {

    private final RestClient restClient;
    private final ObjectMapper objectMapper = new ObjectMapper();

    @Value("${smartflow.ai-service.base-url:http://localhost:8000}")
    private String aiServiceBaseUrl;

    public AiService(@Qualifier("aiServiceRestClient") RestClient restClient) {
        this.restClient = restClient;
    }

    // ─── Health ──────────────────────────────────────────────────────────────

    @SuppressWarnings("unchecked")
    public Map<String, Object> getHealth() {
        return callGet("/health");
    }

    // ─── Simulation ───────────────────────────────────────────────────────────

    public Map<String, Object> getSimulationStatus() {
        return callGet("/simulation/status");
    }

    public Map<String, Object> startSimulation(Map<String, Object> request) {
        return callPost("/simulation/start", request);
    }

    public Map<String, Object> pauseSimulation() {
        return callPost("/simulation/pause", null);
    }

    public Map<String, Object> resumeSimulation() {
        return callPost("/simulation/resume", null);
    }

    public Map<String, Object> stopSimulation() {
        return callPost("/simulation/stop", null);
    }

    public Map<String, Object> resetSimulation() {
        return callPost("/simulation/reset", null);
    }

    public Map<String, Object> getSimulationMetrics() {
        return callGet("/simulation/metrics");
    }

    public Map<String, Object> getScenarios() {
        return callGet("/simulation/scenarios");
    }

    public Map<String, Object> activateScenarioIncident() {
        return callPost("/simulation/scenario/activate", null);
    }

    public Map<String, Object> clearScenarioIncident() {
        return callPost("/simulation/scenario/clear", null);
    }

    // ─── Training ─────────────────────────────────────────────────────────────

    public Map<String, Object> getTrainingStatus() {
        return callGet("/training/status");
    }

    public Map<String, Object> getTrainingHistory() {
        return callGet("/training/history");
    }

    public Map<String, Object> startTraining(Map<String, Object> request) {
        return callPost("/training/start", request);
    }

    public Map<String, Object> stopTraining() {
        return callPost("/training/stop", null);
    }

    public Map<String, Object> startEvaluation(Map<String, Object> request) {
        return callPost("/training/evaluation/start", request);
    }

    // ─── Internal Helpers ─────────────────────────────────────────────────────

    @SuppressWarnings("unchecked")
    private Map<String, Object> callGet(String path) {
        try {
            return restClient.get()
                    .uri(path)
                    .retrieve()
                    .body(Map.class);
        } catch (ResourceAccessException e) {
            throw new AiServiceException(
                    "Python AI service is not reachable at " + aiServiceBaseUrl,
                    HttpStatus.SERVICE_UNAVAILABLE,
                    e);
        } catch (RestClientResponseException e) {
            throw translateResponseException("GET " + path, e);
        } catch (RestClientException e) {
            throw new AiServiceException("AI service call failed [GET " + path + "]: " + e.getMessage(), e);
        }
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> callPost(String path, Object body) {
        try {
            var request = restClient.post().uri(path);
            if (body != null) {
                return request.body(body).retrieve().body(Map.class);
            } else {
                return request.retrieve().body(Map.class);
            }
        } catch (ResourceAccessException e) {
            throw new AiServiceException(
                    "Python AI service is not reachable at " + aiServiceBaseUrl,
                    HttpStatus.SERVICE_UNAVAILABLE,
                    e);
        } catch (RestClientResponseException e) {
            throw translateResponseException("POST " + path, e);
        } catch (RestClientException e) {
            throw new AiServiceException("AI service call failed [POST " + path + "]: " + e.getMessage(), e);
        }
    }

    private AiServiceException translateResponseException(String operation, RestClientResponseException e) {
        HttpStatus status = HttpStatus.resolve(e.getStatusCode().value());
        if (status == null) {
            status = HttpStatus.BAD_GATEWAY;
        }
        String detail = extractDetail(e.getResponseBodyAsString());
        String message = detail != null && !detail.isBlank()
                ? detail
                : "AI service call failed [" + operation + "]: HTTP " + e.getStatusCode().value();
        return new AiServiceException(message, status, e);
    }

    private String extractDetail(String responseBody) {
        if (responseBody == null || responseBody.isBlank()) {
            return null;
        }
        try {
            JsonNode node = objectMapper.readTree(responseBody);
            if (node.has("detail") && !node.get("detail").isNull()) {
                return node.get("detail").asText();
            }
        } catch (Exception ignored) {
            // Non-JSON response body
        }
        return responseBody;
    }
}
