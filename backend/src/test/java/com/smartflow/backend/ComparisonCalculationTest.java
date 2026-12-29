package com.smartflow.backend;

import com.smartflow.backend.controller.DashboardController;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.assertj.core.api.Assertions.*;

/**
 * Unit tests for the performance comparison calculation logic.
 * Tests improvement percentage formulas directly without Spring context.
 */
class ComparisonCalculationTest {

    /**
     * Helper: reproduce the comparison logic from DashboardController.
     */
    private Map<String, Object> buildMetricComparison(
            String name, Double baseline, Double ai, boolean lowerIsBetter) {

        Map<String, Object> m = new java.util.LinkedHashMap<>();
        m.put("name", name);
        m.put("baseline", baseline);
        m.put("ai", ai);
        m.put("lowerIsBetter", lowerIsBetter);

        if (baseline == null || ai == null) {
            m.put("improvementPct", null);
            m.put("improvementLabel", "N/A (data not available)");
        } else if (baseline == 0.0) {
            m.put("improvementPct", null);
            m.put("improvementLabel", "N/A (baseline is zero)");
        } else {
            double improvement;
            if (lowerIsBetter) {
                improvement = ((baseline - ai) / Math.abs(baseline)) * 100.0;
            } else {
                improvement = ((ai - baseline) / Math.abs(baseline)) * 100.0;
            }
            m.put("improvementPct", Math.round(improvement * 100.0) / 100.0);
            m.put("improvementLabel",
                    String.format("%.1f%% %s", Math.abs(improvement),
                            improvement >= 0 ? "improvement" : "degradation"));
        }
        return m;
    }

    @Test
    @DisplayName("Lower waiting time in AI = improvement")
    void testLowerIsBetterImprovement() {
        Map<String, Object> result = buildMetricComparison(
                "Waiting Time", 60.0, 40.0, true);

        assertThat((double) result.get("improvementPct")).isEqualTo(33.33);
        assertThat(result.get("improvementLabel").toString()).contains("improvement");
    }

    @Test
    @DisplayName("Higher waiting time in AI = degradation")
    void testLowerIsBetterDegradation() {
        Map<String, Object> result = buildMetricComparison(
                "Waiting Time", 40.0, 60.0, true);

        assertThat((double) result.get("improvementPct")).isNegative();
        assertThat(result.get("improvementLabel").toString()).contains("degradation");
    }

    @Test
    @DisplayName("Higher throughput in AI = improvement")
    void testHigherIsBetterImprovement() {
        Map<String, Object> result = buildMetricComparison(
                "Throughput", 500.0, 600.0, false);

        assertThat((double) result.get("improvementPct")).isEqualTo(20.0);
        assertThat(result.get("improvementLabel").toString()).contains("improvement");
    }

    @Test
    @DisplayName("Null values return undefined improvement")
    void testNullValues() {
        Map<String, Object> result = buildMetricComparison(
                "Waiting Time", null, null, true);

        assertThat(result.get("improvementPct")).isNull();
        assertThat(result.get("improvementLabel").toString()).contains("N/A");
    }

    @Test
    @DisplayName("Zero baseline returns undefined improvement")
    void testZeroBaseline() {
        Map<String, Object> result = buildMetricComparison(
                "Waiting Time", 0.0, 10.0, true);

        assertThat(result.get("improvementPct")).isNull();
        assertThat(result.get("improvementLabel").toString()).contains("N/A");
    }
}
