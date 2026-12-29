package com.smartflow.backend.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.RestClient;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

import java.util.ArrayList;
import java.util.List;

/**
 * Web and HTTP client configuration for SmartFlow AI backend.
 *
 * <p>Configures:
 * <ul>
 *   <li>CORS for the deployed React frontend and local development</li>
 *   <li>RestClient with explicit timeouts and optional auth token for the Python AI service</li>
 * </ul>
 */
@Configuration
public class WebConfig implements WebMvcConfigurer {

    @Value("${smartflow.ai-service.base-url:http://localhost:8000}")
    private String aiServiceBaseUrl;

    @Value("${smartflow.ai-service.auth-token:}")
    private String aiServiceAuthToken;

    @Value("${smartflow.ai-service.connect-timeout-seconds:15}")
    private int connectTimeoutSeconds;

    @Value("${smartflow.ai-service.timeout-seconds:120}")
    private int readTimeoutSeconds;

    @Value("${cors.allowed-origins:https://*.onrender.com,http://localhost:5173,http://localhost:3000}")
    private String[] allowedOrigins;

    /**
     * Configure CORS without allowCredentials(true) so origin patterns work safely in production.
     * Strips accidental quotes/trailing slashes and ensures Render static sites remain reachable.
     */
    @Override
    public void addCorsMappings(CorsRegistry registry) {
        List<String> cleanPatterns = new ArrayList<>();
        if (allowedOrigins != null) {
            for (String raw : allowedOrigins) {
                if (raw == null) continue;
                String cleaned = raw.trim()
                        .replaceAll("^[\"']+|[\"']+$", "")
                        .replaceAll("/+$", "");
                if (!cleaned.isEmpty() && !cleanPatterns.contains(cleaned)) {
                    cleanPatterns.add(cleaned);
                }
            }
        }
        if (!cleanPatterns.contains("*")) {
            for (String fallback : List.of("https://*.onrender.com", "http://localhost:5173")) {
                if (!cleanPatterns.contains(fallback)) {
                    cleanPatterns.add(fallback);
                }
            }
        }

        registry.addMapping("/api/**")
                .allowedOriginPatterns(cleanPatterns.toArray(new String[0]))
                .allowedMethods("GET", "POST", "PUT", "DELETE", "OPTIONS")
                .allowedHeaders("*")
                .allowCredentials(false)
                .maxAge(3600);
    }

    /**
     * HTTP client for the Python AI service with connect and read timeouts.
     */
    @Bean(name = "aiServiceRestClient")
    public RestClient aiServiceRestClient() {
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(connectTimeoutSeconds * 1000);
        factory.setReadTimeout(readTimeoutSeconds * 1000);

        String normalizedBaseUrl = normalizeServiceUrl(aiServiceBaseUrl);

        RestClient.Builder builder = RestClient.builder()
                .baseUrl(normalizedBaseUrl)
                .requestFactory(factory)
                .defaultHeader("Content-Type", "application/json")
                .defaultHeader("Accept", "application/json");

        if (aiServiceAuthToken != null && !aiServiceAuthToken.isBlank()) {
            builder.defaultHeader("X-AI-Service-Token", aiServiceAuthToken.trim());
        }

        return builder.build();
    }

    private String normalizeServiceUrl(String raw) {
        String trimmed = raw == null ? "" : raw.trim().replaceAll("^[\"']+|[\"']+$", "").replaceAll("/+$", "");
        if (trimmed.isEmpty()) {
            return "http://localhost:8000";
        }
        if (!trimmed.startsWith("http://") && !trimmed.startsWith("https://")) {
            boolean isLocal = trimmed.startsWith("localhost") || trimmed.startsWith("127.");
            return (isLocal || trimmed.contains(":")) ? "http://" + trimmed : "https://" + trimmed;
        }
        return trimmed;
    }
}
