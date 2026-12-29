package com.smartflow.backend.repository;

import com.smartflow.backend.model.TrainingEpisode;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;

/**
 * Spring Data JPA repository for TrainingEpisode entities.
 */
@Repository
public interface TrainingEpisodeRepository extends JpaRepository<TrainingEpisode, Long> {

    /** Find all episodes ordered by episode number. */
    List<TrainingEpisode> findAllByOrderByEpisodeNumberAsc();

    /** Find the most recent N episodes. */
    List<TrainingEpisode> findTop50ByOrderByEpisodeNumberDesc();
}
