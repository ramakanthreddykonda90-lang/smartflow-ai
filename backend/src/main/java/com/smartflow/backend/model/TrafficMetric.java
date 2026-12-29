package com.smartflow.backend.model;

import com.fasterxml.jackson.annotation.JsonIgnore;
import jakarta.persistence.*;
import lombok.*;
import org.hibernate.annotations.CreationTimestamp;

import java.time.LocalDateTime;

/**
 * Periodic traffic metrics snapshot linked to a {@link SimulationRun}.
 * Persisted at a configurable interval (default 5s) to keep DB load low.
 */
@Entity
@Table(
    name = "traffic_metrics",
    uniqueConstraints = {
        @UniqueConstraint(
            name = "uk_traffic_metrics_exp_ts",
            columnNames = {"experiment_id", "simulation_timestamp"}
        )
    },
    indexes = {
        @Index(name = "idx_traffic_metrics_experiment_id", columnList = "experiment_id"),
        @Index(name = "idx_traffic_metrics_sim_ts", columnList = "simulation_timestamp")
    }
)
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class TrafficMetric {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @JsonIgnore
    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(
        name = "experiment_id",
        nullable = false,
        foreignKey = @ForeignKey(name = "fk_traffic_metrics_experiment")
    )
    private SimulationRun experiment;

    @Column(name = "simulation_timestamp", nullable = false)
    private Double simulationTimestamp;

    @CreationTimestamp
    @Column(name = "recorded_at", nullable = false, updatable = false)
    private LocalDateTime recordedAt;

    @Column(name = "total_vehicle_count")
    private Integer totalVehicleCount;

    @Column(name = "average_waiting_time")
    private Double averageWaitingTime;

    @Column(name = "average_queue_length")
    private Double averageQueueLength;

    @Column(name = "average_travel_time")
    private Double averageTravelTime;

    @Column(name = "vehicle_throughput")
    private Double vehicleThroughput;

    @Column(name = "traffic_density")
    private Double trafficDensity;

    @Column(name = "signal_phase")
    private Integer signalPhase;

    @Column(name = "controller_type", length = 20)
    private String controllerType;

    @Column(name = "scenario_type", length = 40)
    private String scenarioType;

    @Transient
    public Long getExperimentId() {
        return experiment != null ? experiment.getId() : null;
    }
}
