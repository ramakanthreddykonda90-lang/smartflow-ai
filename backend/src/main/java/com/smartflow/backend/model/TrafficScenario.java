package com.smartflow.backend.model;

import com.fasterxml.jackson.annotation.JsonIgnore;
import jakarta.persistence.*;
import lombok.*;
import org.hibernate.annotations.CreationTimestamp;

import java.time.LocalDateTime;

/**
 * JPA Entity storing real-world traffic scenario configuration and lifecycle
 * for a simulation experiment.
 */
@Entity
@Table(
    name = "traffic_scenarios",
    indexes = {
        @Index(name = "idx_scenarios_type", columnList = "scenario_type"),
        @Index(name = "idx_scenarios_experiment_id", columnList = "experiment_id"),
        @Index(name = "idx_scenarios_status", columnList = "status")
    }
)
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class TrafficScenario {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @JsonIgnore
    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(
        name = "experiment_id",
        nullable = false,
        foreignKey = @ForeignKey(name = "fk_traffic_scenarios_experiment")
    )
    private SimulationRun experiment;

    @Column(name = "scenario_name", nullable = false, length = 120)
    private String scenarioName;

    @Column(name = "scenario_type", nullable = false, length = 40)
    private String scenarioType;

    @Column(name = "description", length = 500)
    private String description;

    @Column(name = "configuration", length = 1500)
    private String configuration;

    @CreationTimestamp
    @Column(name = "start_time", nullable = false, updatable = false)
    private LocalDateTime startTime;

    @Column(name = "end_time")
    private LocalDateTime endTime;

    @Column(name = "status", nullable = false, length = 30)
    @Builder.Default
    private String status = "active";

    @Transient
    public Long getExperimentId() {
        return experiment != null ? experiment.getId() : null;
    }
}
