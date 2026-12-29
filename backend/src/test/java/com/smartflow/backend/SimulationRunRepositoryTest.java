package com.smartflow.backend;

import com.smartflow.backend.model.SimulationRun;
import com.smartflow.backend.repository.SimulationRunRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.orm.jpa.DataJpaTest;
import org.springframework.test.context.ActiveProfiles;

import java.util.List;

import static org.assertj.core.api.Assertions.*;

/**
 * Integration tests for SimulationRunRepository.
 * Uses H2 in-memory database (application-test.yml).
 */
@DataJpaTest
@ActiveProfiles("test")
class SimulationRunRepositoryTest {

    @Autowired
    private SimulationRunRepository repository;

    @BeforeEach
    void setUp() {
        repository.deleteAll();
    }

    @Test
    @DisplayName("Should save and retrieve a simulation run")
    void testSaveAndRetrieve() {
        SimulationRun run = SimulationRun.builder()
                .strategy("fixed_time")
                .controllerMode("evaluation")
                .demand("medium")
                .durationSeconds(3600)
                .seed(42)
                .status("completed")
                .avgWaitingTime(45.2)
                .avgQueueLength(3.1)
                .completedTrips(150)
                .throughputVph(540.0)
                .build();

        SimulationRun saved = repository.save(run);

        assertThat(saved.getId()).isNotNull();
        assertThat(saved.getStrategy()).isEqualTo("fixed_time");
        assertThat(saved.getStatus()).isEqualTo("completed");
        assertThat(saved.getAvgWaitingTime()).isEqualTo(45.2);
    }

    @Test
    @DisplayName("Should find completed runs ordered by date")
    void testFindCompletedRuns() {
        repository.save(SimulationRun.builder()
                .strategy("fixed_time").controllerMode("evaluation")
                .demand("medium").durationSeconds(3600).seed(42)
                .status("completed").build());

        repository.save(SimulationRun.builder()
                .strategy("dqn").controllerMode("evaluation")
                .demand("medium").durationSeconds(3600).seed(42)
                .status("running").build());

        List<SimulationRun> completed = repository.findCompletedRuns();
        assertThat(completed).hasSize(1);
        assertThat(completed.get(0).getStrategy()).isEqualTo("fixed_time");
    }

    @Test
    @DisplayName("Should count runs by status")
    void testCountByStatus() {
        repository.save(SimulationRun.builder()
                .strategy("fixed_time").controllerMode("evaluation")
                .demand("medium").durationSeconds(3600).seed(42)
                .status("completed").build());
        repository.save(SimulationRun.builder()
                .strategy("dqn").controllerMode("evaluation")
                .demand("medium").durationSeconds(3600).seed(42)
                .status("completed").build());

        long count = repository.countByStatus("completed");
        assertThat(count).isEqualTo(2);
    }

    @Test
    @DisplayName("Should find recent runs")
    void testFindRecentRuns() {
        repository.save(SimulationRun.builder()
                .strategy("fixed_time").status("completed").build());
        repository.save(SimulationRun.builder()
                .strategy("dqn").status("completed").build());

        List<SimulationRun> recent = repository.findRecentRuns(1);
        assertThat(recent).hasSize(1);
    }
}
