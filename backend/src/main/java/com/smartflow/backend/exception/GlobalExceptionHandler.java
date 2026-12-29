package com.smartflow.backend.exception;

import lombok.extern.slf4j.Slf4j;
import org.springframework.dao.DataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ProblemDetail;
import org.springframework.validation.FieldError;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

import java.net.URI;
import java.time.Instant;
import java.util.HashMap;
import java.util.Map;

/**
 * Global exception handler for the SmartFlow AI REST API.
 *
 * <p>Returns RFC 7807 Problem Detail responses for all errors,
 * ensuring consistent error format across all endpoints.
 */
@RestControllerAdvice
@Slf4j
public class GlobalExceptionHandler {

    /**
     * Handle validation errors (e.g., @Valid request body failures).
     */
    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ProblemDetail handleValidationErrors(MethodArgumentNotValidException ex) {
        ProblemDetail pd = ProblemDetail.forStatus(HttpStatus.BAD_REQUEST);
        pd.setTitle("Validation Failed");
        pd.setType(URI.create("urn:smartflow:validation-error"));

        Map<String, String> errors = new HashMap<>();
        for (FieldError fe : ex.getBindingResult().getFieldErrors()) {
            errors.put(fe.getField(), fe.getDefaultMessage());
        }
        pd.setProperty("errors", errors);
        pd.setProperty("timestamp", Instant.now().toString());
        return pd;
    }

    /**
     * Handle bad input arguments (e.g., comparing an experiment to itself).
     */
    @ExceptionHandler(IllegalArgumentException.class)
    public ProblemDetail handleIllegalArgument(IllegalArgumentException ex) {
        log.warn("Invalid argument: {}", ex.getMessage());
        ProblemDetail pd = ProblemDetail.forStatus(HttpStatus.BAD_REQUEST);
        pd.setTitle("Invalid Request");
        pd.setDetail(ex.getMessage());
        pd.setType(URI.create("urn:smartflow:bad-request"));
        pd.setProperty("timestamp", Instant.now().toString());
        return pd;
    }

    /**
     * Handle invalid simulation state transitions.
     */
    @ExceptionHandler(IllegalStateException.class)
    public ProblemDetail handleIllegalState(IllegalStateException ex) {
        log.warn("Illegal state: {}", ex.getMessage());
        ProblemDetail pd = ProblemDetail.forStatus(HttpStatus.CONFLICT);
        pd.setTitle("Invalid Operation");
        pd.setDetail(ex.getMessage());
        pd.setType(URI.create("urn:smartflow:invalid-state"));
        pd.setProperty("timestamp", Instant.now().toString());
        return pd;
    }

    /**
     * Handle resource not found.
     */
    @ExceptionHandler(ResourceNotFoundException.class)
    public ProblemDetail handleNotFound(ResourceNotFoundException ex) {
        ProblemDetail pd = ProblemDetail.forStatus(HttpStatus.NOT_FOUND);
        pd.setTitle("Resource Not Found");
        pd.setDetail(ex.getMessage());
        pd.setType(URI.create("urn:smartflow:not-found"));
        pd.setProperty("timestamp", Instant.now().toString());
        return pd;
    }

    /**
     * Handle Python AI service communication errors.
     */
    @ExceptionHandler(AiServiceException.class)
    public ProblemDetail handleAiServiceError(AiServiceException ex) {
        log.error("AI service error ({}): {}", ex.getStatus(), ex.getMessage());
        ProblemDetail pd = ProblemDetail.forStatus(ex.getStatus());
        pd.setTitle("AI Service Error");
        pd.setDetail(ex.getMessage());
        pd.setType(URI.create("urn:smartflow:ai-service-error"));
        pd.setProperty("timestamp", Instant.now().toString());
        return pd;
    }

    /**
     * Handle database connectivity or persistence failures cleanly.
     */
    @ExceptionHandler(DataAccessException.class)
    public ProblemDetail handleDatabaseError(DataAccessException ex) {
        log.error("Database error: {}", ex.getMessage());
        ProblemDetail pd = ProblemDetail.forStatus(HttpStatus.SERVICE_UNAVAILABLE);
        pd.setTitle("Database Unavailable");
        pd.setDetail("Could not read or save data in the database. Check database connectivity and configuration.");
        pd.setType(URI.create("urn:smartflow:database-error"));
        pd.setProperty("timestamp", Instant.now().toString());
        return pd;
    }

    /**
     * Catch-all handler for unexpected errors.
     */
    @ExceptionHandler(Exception.class)
    public ProblemDetail handleGeneric(Exception ex) {
        log.error("Unexpected error", ex);
        ProblemDetail pd = ProblemDetail.forStatus(HttpStatus.INTERNAL_SERVER_ERROR);
        pd.setTitle("Internal Server Error");
        pd.setDetail("An unexpected error occurred. Check server logs for details.");
        pd.setType(URI.create("urn:smartflow:internal-error"));
        pd.setProperty("timestamp", Instant.now().toString());
        return pd;
    }
}
