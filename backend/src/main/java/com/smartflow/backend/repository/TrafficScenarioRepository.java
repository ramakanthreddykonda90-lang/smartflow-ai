package com.smartflow.backend.repository;

import com.smartflow.backend.model.TrafficScenario;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.Optional;

@Repository
public interface TrafficScenarioRepository extends JpaRepository<TrafficScenario, Long> {

    List<TrafficScenario> findAllByOrderByStartTimeDesc();

    List<TrafficScenario> findByScenarioTypeOrderByStartTimeDesc(String scenarioType);

    Optional<TrafficScenario> findFirstByExperiment_IdOrderByIdDesc(Long experimentId);
}
