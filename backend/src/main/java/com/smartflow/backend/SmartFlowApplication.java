package com.smartflow.backend;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.scheduling.annotation.EnableAsync;
import org.springframework.scheduling.annotation.EnableScheduling;

/**
 * SmartFlow AI Spring Boot Application Entry Point.
 *
 * <p>This is the main class that starts the embedded Tomcat server.
 * {@code @EnableAsync} allows background execution and {@code @EnableScheduling}
 * drives periodic traffic metrics collection during active simulations.
 */
@SpringBootApplication
@EnableAsync
@EnableScheduling
public class SmartFlowApplication {

    public static void main(String[] args) {
        SpringApplication.run(SmartFlowApplication.class, args);
    }
}
