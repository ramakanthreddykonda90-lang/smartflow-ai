package com.smartflow.backend.model;

import jakarta.persistence.*;
import lombok.*;
import org.hibernate.annotations.CreationTimestamp;

import java.time.LocalDateTime;

/**
 * JPA Entity representing a simulation experiment run.
 * Stores metadata and aggregated metrics for each simulation.
 */
@Entity
@Table(
    name = "simulation_runs",
    indexes = {
        @Index(name = "idx_sim_runs_status", columnList = "status"),
        @Index(name = "idx_sim_runs_strategy", columnList = "strategy"),
        @Index(name = "idx_sim_runs_created_at", columnList = "created_at")
    }
)
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class SimulationRun {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    /** Friendly experiment name (e.g. "SmartFlow AI – Medium Traffic (300s)") */
    @Column(name = "experiment_name", length = 120)
    private String experimentName;

    /** Signal control strategy requested: "dqn" or "fixed_time" */
    @Column(nullable = false, length = 50)
    private String strategy;

    /** Effective controller actually executed: "dqn", "fixed_time", or "fixed_time_fallback" */
    @Column(name = "effective_mode", length = 40)
    private String effectiveMode;

    /** Controller mode: "training" or "evaluation" */
    @Column(name = "controller_mode", length = 50)
    private String controllerMode;

    /** Traffic demand level: "low", "medium", "high" */
    @Column(length = 20)
    private String demand;

    /** Real-world traffic scenario type: normal, accident, heavy_rain, waterlogging, peak_hour, road_construction */
    @Column(name = "scenario_type", length = 40)
    @Builder.Default
    private String scenarioType = "normal";

    /** Scenario severity level: low, medium, high */
    @Column(name = "severity", length = 20)
    private String severity;

    /** Affected road or lane target ID (e.g. north_in_0, west_in) */
    @Column(name = "affected_target", length = 80)
    private String affectedTarget;

    /** Last known incident status: inactive, scheduled, active, cleared */
    @Column(name = "incident_status", length = 30)
    private String incidentStatus;

    /** Serialized scenario configuration summary */
    @Column(name = "scenario_config", length = 1500)
    private String scenarioConfig;

    /** Configured simulation duration in seconds */
    @Column(name = "duration_seconds")
    private Integer durationSeconds;

    /** Random seed used */
    private Integer seed;

    /** Simulation status: "running", "paused", "completed", "stopped", "error" */
    @Column(nullable = false, length = 20)
    @Builder.Default
    private String status = "running";

    /** When the simulation was created */
    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private LocalDateTime createdAt;

    /** When the simulation ended (null if still running) */
    @Column(name = "ended_at")
    private LocalDateTime endedAt;

    /** Actual simulated time in seconds */
    @Column(name = "sim_time_seconds")
    private Double simTimeSeconds;

    // ─── Aggregated Metrics ────────────────────────────────────────────────

    @Column(name = "avg_waiting_time")
    private Double avgWaitingTime;

    @Column(name = "avg_queue_length")
    private Double avgQueueLength;

    @Column(name = "avg_travel_time")
    private Double avgTravelTime;

    @Column(name = "completed_trips")
    private Integer completedTrips;

    @Column(name = "throughput_vph")
    private Double throughputVph;

    @Column(name = "traffic_density")
    private Double trafficDensity;

    @Column(name = "total_waiting_time")
    private Double totalWaitingTime;

    @Column(name = "total_reward")
    private Double totalReward;

    @Column(name = "teleports")
    private Integer teleports;

    @Column(name = "collisions")
    private Integer collisions;

    @Column(name = "error_message", length = 1000)
    private String errorMessage;

    /** Standardized uppercase controller type label for reporting/APIs: FIXED_TIME or DQN. */
    @Transient
    public String getControllerType() {
        return "dqn".equalsIgnoreCase(strategy) ? "DQN" : "FIXED_TIME";
    }
}
