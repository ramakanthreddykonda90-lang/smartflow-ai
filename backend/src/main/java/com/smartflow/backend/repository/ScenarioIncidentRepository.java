package com.smartflow.backend.repository;

import com.smartflow.backend.model.ScenarioIncident;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.Optional;

@Repository
public interface ScenarioIncidentRepository extends JpaRepository<ScenarioIncident, Long> {

    List<ScenarioIncident> findAllByOrderByStartTimeDesc();

    List<ScenarioIncident> findByExperiment_IdOrderByStartTimeAsc(Long experimentId);

    Optional<ScenarioIncident> findFirstByExperiment_IdOrderByIdDesc(Long experimentId);
}
