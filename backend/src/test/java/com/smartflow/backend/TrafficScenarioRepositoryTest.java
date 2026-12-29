package com.smartflow.backend;

import com.smartflow.backend.model.ScenarioIncident;
import com.smartflow.backend.model.SimulationRun;
import com.smartflow.backend.model.TrafficScenario;
import com.smartflow.backend.repository.ScenarioIncidentRepository;
import com.smartflow.backend.repository.SimulationRunRepository;
import com.smartflow.backend.repository.TrafficScenarioRepository;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.orm.jpa.DataJpaTest;
import org.springframework.test.context.ActiveProfiles;

import java.time.LocalDateTime;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

@DataJpaTest
@ActiveProfiles("test")
class TrafficScenarioRepositoryTest {

    @Autowired
    private SimulationRunRepository runRepository;

    @Autowired
    private TrafficScenarioRepository scenarioRepository;

    @Autowired
    private ScenarioIncidentRepository incidentRepository;

    @Test
    @DisplayName("Should save and retrieve traffic scenario and linked incident records")
    void testScenarioAndIncidentPersistence() {
        SimulationRun run = runRepository.save(SimulationRun.builder()
                .experimentName("SmartFlow AI (DQN) – Accident Situation (Medium, 180s)")
                .strategy("dqn")
                .effectiveMode("dqn")
                .controllerMode("evaluation")
                .demand("medium")
                .scenarioType("accident")
                .severity("high")
                .affectedTarget("north_in_0")
                .incidentStatus("active")
                .durationSeconds(180)
                .seed(42)
                .status("running")
                .build());

        TrafficScenario scenario = scenarioRepository.save(TrafficScenario.builder()
                .experiment(run)
                .scenarioName("Accident Situation")
                .scenarioType("accident")
                .description("Blocks a selected lane to simulate a stalled vehicle.")
                .configuration("{\"scenario\":\"accident\",\"severity\":\"high\"}")
                .status("running")
                .build());

        ScenarioIncident incident = incidentRepository.save(ScenarioIncident.builder()
                .experiment(run)
                .incidentType("accident")
                .affectedTarget("north_in_0")
                .severity("high")
                .incidentStatus("active")
                .statusMessage("Accident detected on North – Right Lane.")
                .build());

        assertThat(scenario.getId()).isNotNull();
        assertThat(scenario.getExperimentId()).isEqualTo(run.getId());
        assertThat(incident.getId()).isNotNull();
        assertThat(incident.getExperimentId()).isEqualTo(run.getId());

        List<TrafficScenario> byType = scenarioRepository.findByScenarioTypeOrderByStartTimeDesc("accident");
        assertThat(byType).hasSize(1);

        List<ScenarioIncident> byExp = incidentRepository.findByExperiment_IdOrderByStartTimeAsc(run.getId());
        assertThat(byExp).hasSize(1);

        incident.setIncidentStatus("cleared");
        incident.setEndTime(LocalDateTime.now());
        incidentRepository.saveAndFlush(incident);
        assertThat(incidentRepository.findFirstByExperiment_IdOrderByIdDesc(run.getId()))
                .get()
                .extracting(ScenarioIncident::getIncidentStatus)
                .isEqualTo("cleared");
    }
}
