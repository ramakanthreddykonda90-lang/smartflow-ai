package com.smartflow.backend.model;

import com.fasterxml.jackson.annotation.JsonIgnore;
import jakarta.persistence.*;
import lombok.*;
import org.hibernate.annotations.CreationTimestamp;

import java.time.LocalDateTime;

/**
 * JPA Entity storing incident activation, affected lane/road, severity,
 * and clearance timestamps for a simulation experiment.
 */
@Entity
@Table(
    name = "scenario_incidents",
    indexes = {
        @Index(name = "idx_incidents_experiment_id", columnList = "experiment_id"),
        @Index(name = "idx_incidents_type", columnList = "incident_type"),
        @Index(name = "idx_incidents_status", columnList = "incident_status")
    }
)
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class ScenarioIncident {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @JsonIgnore
    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(
        name = "experiment_id",
        nullable = false,
        foreignKey = @ForeignKey(name = "fk_scenario_incidents_experiment")
    )
    private SimulationRun experiment;

    @Column(name = "incident_type", nullable = false, length = 40)
    private String incidentType;

    @Column(name = "affected_target", length = 80)
    private String affectedTarget;

    @Column(name = "severity", length = 20)
    private String severity;

    @CreationTimestamp
    @Column(name = "start_time", nullable = false, updatable = false)
    private LocalDateTime startTime;

    @Column(name = "end_time")
    private LocalDateTime endTime;

    @Column(name = "incident_status", nullable = false, length = 30)
    @Builder.Default
    private String incidentStatus = "scheduled";

    @Column(name = "status_message", length = 300)
    private String statusMessage;

    @Transient
    public Long getExperimentId() {
        return experiment != null ? experiment.getId() : null;
    }
}
