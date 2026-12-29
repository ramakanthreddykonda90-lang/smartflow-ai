package com.smartflow.backend.model;

import jakarta.persistence.*;
import lombok.*;
import org.hibernate.annotations.CreationTimestamp;

import java.time.LocalDateTime;

/**
 * JPA Entity for a DQN training episode record.
 * Stores per-episode metrics, training status, and checkpoint metadata.
 */
@Entity
@Table(
    name = "training_episodes",
    uniqueConstraints = {
        @UniqueConstraint(name = "uk_training_episode_number", columnNames = {"episode_number"})
    },
    indexes = {
        @Index(name = "idx_training_ep_number", columnList = "episode_number"),
        @Index(name = "idx_training_recorded_at", columnList = "recorded_at")
    }
)
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class TrainingEpisode {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "episode_number", nullable = false)
    private Integer episodeNumber;

    @Column(name = "episode_reward")
    private Double episodeReward;

    @Column(name = "avg_loss")
    private Double avgLoss;

    @Column(name = "epsilon")
    private Double epsilon;

    @Column(name = "training_status", length = 30)
    private String trainingStatus;

    @Column(name = "checkpoint_file", length = 255)
    private String checkpointFile;

    @Column(name = "checkpoint_episode")
    private Integer checkpointEpisode;

    @Column(name = "avg_waiting_time")
    private Double avgWaitingTime;

    @Column(name = "avg_queue_length")
    private Double avgQueueLength;

    @Column(name = "throughput_vph")
    private Double throughputVph;

    @Column(name = "completed_trips")
    private Integer completedTrips;

    @CreationTimestamp
    @Column(name = "recorded_at", nullable = false, updatable = false)
    private LocalDateTime recordedAt;
}
