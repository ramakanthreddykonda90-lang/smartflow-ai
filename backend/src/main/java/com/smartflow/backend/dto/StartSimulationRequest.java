package com.smartflow.backend.dto;

import jakarta.validation.constraints.*;
import lombok.Data;

/**
 * Request body for POST /api/simulations.
 */
@Data
public class StartSimulationRequest {

    @NotBlank(message = "strategy must be 'dqn' or 'fixed_time'")
    @Pattern(regexp = "^(dqn|fixed_time)$", message = "strategy must be 'dqn' or 'fixed_time'")
    private String strategy = "fixed_time";

    @Pattern(regexp = "^(training|evaluation)$", message = "controllerMode must be 'training' or 'evaluation'")
    private String controllerMode = "evaluation";

    @Pattern(regexp = "^(low|medium|high)$", message = "demand must be 'low', 'medium', or 'high'")
    private String demand = "medium";

    @Min(value = 60, message = "duration must be at least 60 seconds")
    @Max(value = 7200, message = "duration cannot exceed 7200 seconds (2 hours)")
    private int duration = 3600;

    @Min(0)
    private int seed = 42;

    private boolean useGui = false;

    @Pattern(
        regexp = "^(normal|accident|heavy_rain|waterlogging|peak_hour|road_construction)$",
        message = "Invalid scenarioType"
    )
    private String scenarioType = "normal";

    private String affectedTarget;

    @Pattern(regexp = "^(low|medium|high)$", message = "severity must be 'low', 'medium', or 'high'")
    private String severity = "medium";

    @Min(0)
    @Max(7200)
    private int incidentStartS = 10;

    @Min(0)
    @Max(7200)
    private int incidentDurationS = 0;

    private boolean partialClosure = true;
}
