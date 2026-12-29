package com.smartflow.backend.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.web.client.RestClient;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

/**
 * Web and HTTP client configuration for SmartFlow AI backend.
 *
 * <p>Configures:
 * <ul>
 *   <li>CORS for the React frontend</li>
 *   <li>RestClient with explicit timeouts for communicating with the Python AI service</li>
 * </ul>
 */
@Configuration
public class WebConfig implements WebMvcConfigurer {

    @Value("${smartflow.ai-service.base-url:http://localhost:8000}")
    private String aiServiceBaseUrl;

    @Value("${smartflow.ai-service.connect-timeout-seconds:5}")
    private int connectTimeoutSeconds;

    @Value("${smartflow.ai-service.timeout-seconds:120}")
    private int readTimeoutSeconds;

    @Value("${cors.allowed-origins:http://localhost:5173,http://localhost:3000}")
    private String[] allowedOrigins;

    /**
     * Configure CORS to allow the configured frontend origins or Render origin patterns.
     */
    @Override
    public void addCorsMappings(CorsRegistry registry) {
        String[] cleanOrigins = java.util.Arrays.stream(allowedOrigins)
                .map(String::trim)
                .filter(s -> !s.isEmpty())
                .toArray(String[]::new);

        registry.addMapping("/api/**")
                .allowedOriginPatterns(cleanOrigins.length > 0 ? cleanOrigins : new String[]{"http://localhost:5173"})
                .allowedMethods("GET", "POST", "PUT", "DELETE", "OPTIONS")
                .allowedHeaders("*")
                .allowCredentials(true)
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

        return RestClient.builder()
                .baseUrl(normalizedBaseUrl)
                .requestFactory(factory)
                .defaultHeader("Content-Type", "application/json")
                .defaultHeader("Accept", "application/json")
                .build();
    }

    private String normalizeServiceUrl(String raw) {
        String trimmed = raw == null ? "" : raw.trim().replaceAll("/+$", "");
        if (trimmed.isEmpty()) {
            return "http://localhost:8000";
        }
        if (!trimmed.startsWith("http://") && !trimmed.startsWith("https://")) {
            return "http://" + trimmed;
        }
        return trimmed;
    }
}
