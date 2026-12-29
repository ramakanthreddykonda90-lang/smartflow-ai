package com.smartflow.backend.dto;

import jakarta.validation.constraints.*;
import lombok.Data;

/**
 * Request body for POST /api/ai/train.
 */
@Data
public class StartTrainingRequest {

    @Min(value = 1, message = "numEpisodes must be at least 1")
    @Max(value = 10000, message = "numEpisodes cannot exceed 10000")
    private int numEpisodes = 100;

    @Min(60)
    @Max(7200)
    private int maxStepsPerEpisode = 3600;

    @Pattern(regexp = "^(low|medium|high)$")
    private String demand = "medium";

    @Min(0)
    private int seed = 42;
}
