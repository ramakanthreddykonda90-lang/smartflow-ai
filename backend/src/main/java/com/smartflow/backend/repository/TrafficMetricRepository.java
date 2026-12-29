package com.smartflow.backend.repository;

import com.smartflow.backend.model.TrafficMetric;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;

/**
 * Spring Data JPA repository for periodic {@link TrafficMetric} snapshots.
 */
@Repository
public interface TrafficMetricRepository extends JpaRepository<TrafficMetric, Long> {

    List<TrafficMetric> findByExperiment_IdOrderBySimulationTimestampAsc(Long experimentId);

    boolean existsByExperiment_IdAndSimulationTimestamp(Long experimentId, Double simulationTimestamp);

    long countByExperiment_Id(Long experimentId);
}
