package com.smartflow.backend.repository;

import com.smartflow.backend.model.SimulationRun;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.stereotype.Repository;

import java.util.List;

/**
 * Spring Data JPA repository for SimulationRun entities.
 */
@Repository
public interface SimulationRunRepository extends JpaRepository<SimulationRun, Long> {

    /** Find all completed runs ordered by creation date descending. */
    List<SimulationRun> findByStatusOrderByCreatedAtDesc(String status);

    /** Find all runs by strategy (fixed_time or dqn). */
    List<SimulationRun> findByStrategyOrderByCreatedAtDesc(String strategy);

    /** Count total completed simulations. */
    long countByStatus(String status);

    /** Find the most recent N runs for the dashboard overview. */
    @Query("SELECT s FROM SimulationRun s ORDER BY s.createdAt DESC LIMIT :limit")
    List<SimulationRun> findRecentRuns(int limit);

    /** Find all completed runs (for experiment history). */
    @Query("SELECT s FROM SimulationRun s WHERE s.status IN ('completed', 'stopped') ORDER BY s.createdAt DESC")
    List<SimulationRun> findCompletedRuns();
}
