package com.smartflow.backend;

import com.smartflow.backend.model.SimulationRun;
import com.smartflow.backend.model.TrafficMetric;
import com.smartflow.backend.model.TrainingEpisode;
import com.smartflow.backend.repository.SimulationRunRepository;
import com.smartflow.backend.repository.TrafficMetricRepository;
import com.smartflow.backend.repository.TrainingEpisodeRepository;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.orm.jpa.DataJpaTest;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.test.context.ActiveProfiles;

import java.util.List;

import static org.assertj.core.api.Assertions.*;

@DataJpaTest
@ActiveProfiles("test")
class TrafficMetricRepositoryTest {

    @Autowired
    private SimulationRunRepository runRepository;

    @Autowired
    private TrafficMetricRepository metricRepository;

    @Autowired
    private TrainingEpisodeRepository episodeRepository;

    @Test
    @DisplayName("Should save periodic traffic metrics linked by FK and retrieve in order")
    void testSaveAndQueryMetrics() {
        SimulationRun run = runRepository.save(SimulationRun.builder()
                .experimentName("SmartFlow AI – High Traffic (180s)")
                .strategy("dqn")
                .effectiveMode("dqn")
                .controllerMode("evaluation")
                .demand("high")
                .durationSeconds(180)
                .seed(42)
                .status("running")
                .build());

        assertThat(run.getControllerType()).isEqualTo("DQN");

        metricRepository.save(TrafficMetric.builder()
                .experiment(run)
                .simulationTimestamp(10.0)
                .totalVehicleCount(12)
                .averageWaitingTime(2.5)
                .averageQueueLength(1.0)
                .averageTravelTime(0.0)
                .vehicleThroughput(0.0)
                .trafficDensity(3.06)
                .signalPhase(0)
                .build());

        metricRepository.save(TrafficMetric.builder()
                .experiment(run)
                .simulationTimestamp(5.0)
                .totalVehicleCount(6)
                .averageWaitingTime(1.1)
                .averageQueueLength(0.5)
                .averageTravelTime(0.0)
                .vehicleThroughput(0.0)
                .trafficDensity(1.53)
                .signalPhase(0)
                .build());

        List<TrafficMetric> history =
                metricRepository.findByExperiment_IdOrderBySimulationTimestampAsc(run.getId());

        assertThat(history).hasSize(2);
        assertThat(history.get(0).getSimulationTimestamp()).isEqualTo(5.0);
        assertThat(history.get(1).getSimulationTimestamp()).isEqualTo(10.0);
        assertThat(history.get(0).getExperimentId()).isEqualTo(run.getId());
        assertThat(metricRepository.existsByExperiment_IdAndSimulationTimestamp(run.getId(), 5.0)).isTrue();
        assertThat(metricRepository.countByExperiment_Id(run.getId())).isEqualTo(2L);
    }

    @Test
    @DisplayName("Should reject duplicate (experiment_id, simulation_timestamp)")
    void testUniqueConstraint() {
        SimulationRun run = runRepository.save(SimulationRun.builder()
                .strategy("fixed_time")
                .status("running")
                .build());

        metricRepository.saveAndFlush(TrafficMetric.builder()
                .experiment(run)
                .simulationTimestamp(5.0)
                .totalVehicleCount(4)
                .build());

        assertThatThrownBy(() -> metricRepository.saveAndFlush(TrafficMetric.builder()
                .experiment(run)
                .simulationTimestamp(5.0)
                .totalVehicleCount(9)
                .build()))
                .isInstanceOf(DataIntegrityViolationException.class);
    }

    @Test
    @DisplayName("Should persist training episode status and checkpoint info")
    void testTrainingEpisodeMetadata() {
        TrainingEpisode ep = episodeRepository.saveAndFlush(TrainingEpisode.builder()
                .episodeNumber(1)
                .episodeReward(-1.25)
                .avgLoss(0.04)
                .epsilon(0.995)
                .trainingStatus("completed")
                .checkpointFile("dqn_ep00001.pt")
                .checkpointEpisode(1)
                .avgWaitingTime(2.1)
                .avgQueueLength(1.4)
                .throughputVph(720.0)
                .completedTrips(36)
                .build());

        assertThat(ep.getId()).isNotNull();
        assertThat(ep.getCheckpointFile()).isEqualTo("dqn_ep00001.pt");
        assertThat(ep.getTrainingStatus()).isEqualTo("completed");
    }
}
