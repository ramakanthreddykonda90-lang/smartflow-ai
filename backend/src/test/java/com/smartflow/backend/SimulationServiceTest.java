package com.smartflow.backend;

import com.smartflow.backend.controller.DashboardController;
import com.smartflow.backend.controller.HealthController;
import com.smartflow.backend.exception.AiServiceException;
import com.smartflow.backend.model.SimulationRun;
import com.smartflow.backend.repository.ScenarioIncidentRepository;
import com.smartflow.backend.repository.SimulationRunRepository;
import com.smartflow.backend.repository.TrafficMetricRepository;
import com.smartflow.backend.repository.TrafficScenarioRepository;
import com.smartflow.backend.service.AiService;
import com.smartflow.backend.service.SimulationService;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.HttpStatus;

import javax.sql.DataSource;
import java.util.List;
import java.util.Map;
import java.util.Optional;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class SimulationServiceTest {

    @Mock
    private SimulationRunRepository repository;

    @Mock
    private TrafficMetricRepository metricRepository;

    @Mock
    private TrafficScenarioRepository scenarioRepository;

    @Mock
    private ScenarioIncidentRepository incidentRepository;

    @Mock
    private AiService aiService;

    @Mock
    private DataSource dataSource;

    @InjectMocks
    private SimulationService simulationService;

    @Test
    @DisplayName("Should reject starting when an active run is still running on AI service")
    void testPreventDuplicateStart() {
        SimulationRun running = SimulationRun.builder().id(1L).strategy("dqn").status("running").build();
        when(repository.findAll()).thenReturn(List.of(running));
        when(aiService.getSimulationStatus()).thenReturn(Map.of("status", "running"));

        assertThatThrownBy(() -> simulationService.createAndStart("fixed_time", "evaluation", "medium", 300, 42, false))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("already active");

        verify(aiService, never()).startSimulation(any());
    }

    @Test
    @DisplayName("Should finalize stale running DB run when AI service already completed")
    void testSyncCompletesStaleRun() {
        SimulationRun running = SimulationRun.builder().id(2L).strategy("dqn").status("running").build();
        when(repository.findAll()).thenReturn(List.of(running));
        when(aiService.getSimulationStatus()).thenReturn(Map.of(
                "status", "completed",
                "last_summary", Map.of(
                        "sim_time", 300.0,
                        "avg_waiting_time", 12.5,
                        "avg_queue_length", 2.1,
                        "avg_travel_time", 48.2,
                        "throughput_vph", 720.0,
                        "completed_trips", 60,
                        "total_waiting_time", 900.0
                )
        ));

        simulationService.syncActiveRuns();

        assertThat(running.getStatus()).isEqualTo("completed");
        assertThat(running.getAvgWaitingTime()).isEqualTo(12.5);
        assertThat(running.getAvgTravelTime()).isEqualTo(48.2);
        assertThat(running.getThroughputVph()).isEqualTo(720.0);
        assertThat(running.getCompletedTrips()).isEqualTo(60);
        assertThat(running.getEndedAt()).isNotNull();
        verify(repository).save(running);
    }

    @Test
    @DisplayName("Should handle stop cleanly when AI service already finished (409)")
    void testStopWhenAlreadyCompleted() {
        SimulationRun running = SimulationRun.builder().id(3L).strategy("fixed_time").status("running").build();
        when(repository.findById(3L)).thenReturn(Optional.of(running));
        when(aiService.stopSimulation()).thenThrow(new AiServiceException("Already completed", HttpStatus.CONFLICT));
        when(aiService.getSimulationStatus()).thenReturn(Map.of(
                "status", "completed",
                "last_summary", Map.of(
                        "avg_waiting_time", 18.0,
                        "avg_queue_length", 3.4,
                        "completed_trips", 50,
                        "throughput_vph", 600.0
                )
        ));
        when(repository.save(any(SimulationRun.class))).thenAnswer(inv -> inv.getArgument(0));

        SimulationRun result = simulationService.stop(3L);
        assertThat(result.getStatus()).isEqualTo("completed");
        assertThat(result.getCompletedTrips()).isEqualTo(50);
    }

    @Test
    @DisplayName("Should reject comparing an experiment against itself")
    void testCompareSameIdThrows() {
        HealthController healthController = new HealthController(aiService, dataSource);
        DashboardController controller = new DashboardController(simulationService, aiService, healthController);
        assertThatThrownBy(() -> controller.compareExperiments(5L, 5L))
                .isInstanceOf(IllegalArgumentException.class)
                .hasMessageContaining("two different");
    }

    @Test
    @DisplayName("Should return UP status from /api/health/live without DB dependency")
    void testHealthLivenessReturnsUp() {
        HealthController healthController = new HealthController(aiService, dataSource);
        Map<String, Object> body = healthController.liveness();
        assertThat(body.get("status")).isEqualTo("up");
        assertThat(body.get("service")).isEqualTo("SmartFlow AI Backend");
    }

    @Test
    @DisplayName("Should reject pause when simulation is stopped")
    void testPauseInvalidState() {
        SimulationRun stopped = SimulationRun.builder().id(4L).status("stopped").build();
        when(repository.findById(4L)).thenReturn(Optional.of(stopped));

        assertThatThrownBy(() -> simulationService.pause(4L))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("Cannot pause");
    }
}
