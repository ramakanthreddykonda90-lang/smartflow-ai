package com.smartflow.backend.service;

import com.smartflow.backend.model.TrainingEpisode;
import com.smartflow.backend.repository.TrainingEpisodeRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Service;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Service for training episode history persistence.
 * Syncs training history from the Python AI service to MySQL.
 */
@Service
@RequiredArgsConstructor
@Slf4j
public class TrainingService {

    private final TrainingEpisodeRepository repository;
    private final AiService aiService;

    /**
     * Fetch training history from the Python service and return it.
     * Also persists new episodes to MySQL if they don't exist yet.
     */
    @SuppressWarnings("unchecked")
    public Map<String, Object> getHistory() {
        try {
            Map<String, Object> remote = aiService.getTrainingHistory();

            // Sync new episodes to DB
            if (remote.containsKey("history")) {
                syncEpisodes((List<Map<String, Object>>) remote.get("history"));
            }

            return remote;
        } catch (Exception e) {
            log.warn("Could not fetch training history from AI service: {}", e.getMessage());

            // Fall back to DB
            List<TrainingEpisode> dbHistory = repository.findAllByOrderByEpisodeNumberAsc();
            Map<String, Object> fallback = new HashMap<>();
            fallback.put("total_episodes", dbHistory.size());
            fallback.put("history", dbHistory.stream().map(ep -> {
                Map<String, Object> m = new HashMap<>();
                m.put("episode", ep.getEpisodeNumber());
                m.put("reward", ep.getEpisodeReward());
                m.put("loss", ep.getAvgLoss());
                m.put("epsilon", ep.getEpsilon());
                m.put("avg_waiting_time", ep.getAvgWaitingTime());
                m.put("avg_queue_length", ep.getAvgQueueLength());
                m.put("throughput", ep.getThroughputVph());
                m.put("completed_trips", ep.getCompletedTrips());
                m.put("training_status", ep.getTrainingStatus());
                m.put("checkpoint_file", ep.getCheckpointFile());
                m.put("checkpoint_episode", ep.getCheckpointEpisode());
                return m;
            }).toList());
            fallback.put("source", "database_fallback");
            return fallback;
        }
    }

    private void syncEpisodes(List<Map<String, Object>> episodes) {
        if (episodes == null || episodes.isEmpty()) return;

        // Load existing episodes once to avoid O(N^2) queries
        Map<Integer, TrainingEpisode> existingByNum = new HashMap<>();
        for (TrainingEpisode existing : repository.findAllByOrderByEpisodeNumberAsc()) {
            existingByNum.put(existing.getEpisodeNumber(), existing);
        }

        for (Map<String, Object> ep : episodes) {
            try {
                if (!(ep.get("episode") instanceof Number epNum)) continue;
                int episodeNum = epNum.intValue();

                TrainingEpisode entity = existingByNum.getOrDefault(
                        episodeNum,
                        TrainingEpisode.builder().episodeNumber(episodeNum).build()
                );

                entity.setEpisodeReward(getDouble(ep, "reward"));
                entity.setAvgLoss(getDouble(ep, "loss"));
                entity.setEpsilon(getDouble(ep, "epsilon"));
                if (ep.get("training_status") instanceof String ts) {
                    entity.setTrainingStatus(ts);
                }
                if (ep.get("checkpoint_file") instanceof String cf) {
                    entity.setCheckpointFile(cf);
                }
                if (ep.get("checkpoint_episode") instanceof Number ce) {
                    entity.setCheckpointEpisode(ce.intValue());
                }
                entity.setAvgWaitingTime(getDouble(ep, "avg_waiting_time"));
                entity.setAvgQueueLength(getDouble(ep, "avg_queue_length"));
                entity.setThroughputVph(getDouble(ep, "throughput"));
                entity.setCompletedTrips(ep.get("completed_trips") instanceof Number n
                        ? n.intValue() : null);

                repository.save(entity);
                existingByNum.put(episodeNum, entity);
            } catch (Exception e) {
                log.debug("Could not sync episode: {}", e.getMessage());
            }
        }
    }

    private Double getDouble(Map<String, Object> map, String key) {
        Object val = map.get(key);
        if (val instanceof Number n) return n.doubleValue();
        return null;
    }
}
