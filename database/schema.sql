-- ============================================================================
-- SmartFlow AI – MySQL 8.0 Database Schema
-- ============================================================================
-- Creates all tables for experiments, periodic metrics, AI training episodes,
-- real-world traffic scenarios, and scenario incidents.
--
-- Example:
--   mysql -u root -p < database/schema.sql
-- ============================================================================

CREATE DATABASE IF NOT EXISTS smartflow_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE smartflow_db;

-- ─── A. Simulation Experiments ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS simulation_runs (
    id                  BIGINT NOT NULL AUTO_INCREMENT,
    experiment_name     VARCHAR(120) NULL,
    strategy            VARCHAR(50) NOT NULL,            -- 'fixed_time' or 'dqn'
    effective_mode      VARCHAR(40) NULL,                -- 'fixed_time', 'dqn', 'fixed_time_fallback'
    controller_mode     VARCHAR(50) NULL,                -- 'evaluation' or 'training'
    demand              VARCHAR(20) NULL,                -- 'low', 'medium', 'high'
    scenario_type       VARCHAR(40) NULL DEFAULT 'normal',
    severity            VARCHAR(20) NULL,
    affected_target     VARCHAR(80) NULL,
    incident_status     VARCHAR(30) NULL,
    scenario_config     VARCHAR(1500) NULL,
    duration_seconds    INT NULL,
    seed                INT NULL,
    status              VARCHAR(20) NOT NULL DEFAULT 'running',
    created_at          DATETIME(6) NOT NULL,
    ended_at            DATETIME(6) NULL,
    sim_time_seconds    DOUBLE NULL,
    avg_waiting_time    DOUBLE NULL,
    avg_queue_length    DOUBLE NULL,
    avg_travel_time     DOUBLE NULL,
    completed_trips     INT NULL,
    throughput_vph      DOUBLE NULL,
    traffic_density     DOUBLE NULL,
    total_waiting_time  DOUBLE NULL,
    total_reward        DOUBLE NULL,
    teleports           INT NULL,
    collisions          INT NULL,
    error_message       VARCHAR(1000) NULL,
    PRIMARY KEY (id),
    INDEX idx_sim_runs_status (status),
    INDEX idx_sim_runs_strategy (strategy),
    INDEX idx_sim_runs_scenario_type (scenario_type),
    INDEX idx_sim_runs_created_at (created_at)
) ENGINE=InnoDB;

-- ─── B. Periodic Traffic Metrics (time-series per experiment) ────────────────
CREATE TABLE IF NOT EXISTS traffic_metrics (
    id                    BIGINT NOT NULL AUTO_INCREMENT,
    experiment_id         BIGINT NOT NULL,
    simulation_timestamp  DOUBLE NOT NULL,
    recorded_at           DATETIME(6) NOT NULL,
    total_vehicle_count   INT NULL,
    average_waiting_time  DOUBLE NULL,
    average_queue_length  DOUBLE NULL,
    average_travel_time   DOUBLE NULL,
    vehicle_throughput    DOUBLE NULL,
    traffic_density       DOUBLE NULL,
    signal_phase          INT NULL,
    controller_type       VARCHAR(20) NULL,
    scenario_type         VARCHAR(40) NULL,
    PRIMARY KEY (id),
    CONSTRAINT fk_traffic_metrics_experiment
        FOREIGN KEY (experiment_id) REFERENCES simulation_runs (id)
        ON DELETE CASCADE,
    CONSTRAINT uk_traffic_metrics_exp_ts
        UNIQUE (experiment_id, simulation_timestamp),
    INDEX idx_traffic_metrics_experiment_id (experiment_id),
    INDEX idx_traffic_metrics_sim_ts (simulation_timestamp)
) ENGINE=InnoDB;

-- ─── C. Traffic Scenario Details ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS traffic_scenarios (
    id              BIGINT NOT NULL AUTO_INCREMENT,
    experiment_id   BIGINT NOT NULL,
    scenario_name   VARCHAR(120) NOT NULL,
    scenario_type   VARCHAR(40) NOT NULL,
    description     VARCHAR(500) NULL,
    configuration   VARCHAR(1500) NULL,
    start_time      DATETIME(6) NOT NULL,
    end_time        DATETIME(6) NULL,
    status          VARCHAR(30) NOT NULL DEFAULT 'active',
    PRIMARY KEY (id),
    CONSTRAINT fk_traffic_scenarios_experiment
        FOREIGN KEY (experiment_id) REFERENCES simulation_runs (id)
        ON DELETE CASCADE,
    INDEX idx_scenarios_type (scenario_type),
    INDEX idx_scenarios_experiment_id (experiment_id),
    INDEX idx_scenarios_status (status)
) ENGINE=InnoDB;

-- ─── D. Scenario Incidents ───────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS scenario_incidents (
    id               BIGINT NOT NULL AUTO_INCREMENT,
    experiment_id    BIGINT NOT NULL,
    incident_type    VARCHAR(40) NOT NULL,
    affected_target  VARCHAR(80) NULL,
    severity         VARCHAR(20) NULL,
    start_time       DATETIME(6) NOT NULL,
    end_time         DATETIME(6) NULL,
    incident_status  VARCHAR(30) NOT NULL DEFAULT 'scheduled',
    status_message   VARCHAR(300) NULL,
    PRIMARY KEY (id),
    CONSTRAINT fk_scenario_incidents_experiment
        FOREIGN KEY (experiment_id) REFERENCES simulation_runs (id)
        ON DELETE CASCADE,
    INDEX idx_incidents_experiment_id (experiment_id),
    INDEX idx_incidents_type (incident_type),
    INDEX idx_incidents_status (incident_status)
) ENGINE=InnoDB;

-- ─── E. AI Training Episodes ─────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS training_episodes (
    id                  BIGINT NOT NULL AUTO_INCREMENT,
    episode_number      INT NOT NULL,
    episode_reward      DOUBLE NULL,
    avg_loss            DOUBLE NULL,
    epsilon             DOUBLE NULL,
    training_status     VARCHAR(30) NULL,
    checkpoint_file     VARCHAR(255) NULL,
    checkpoint_episode  INT NULL,
    avg_waiting_time    DOUBLE NULL,
    avg_queue_length    DOUBLE NULL,
    throughput_vph      DOUBLE NULL,
    completed_trips     INT NULL,
    recorded_at         DATETIME(6) NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uk_training_episode_number UNIQUE (episode_number),
    INDEX idx_training_ep_number (episode_number),
    INDEX idx_training_recorded_at (recorded_at)
) ENGINE=InnoDB;
