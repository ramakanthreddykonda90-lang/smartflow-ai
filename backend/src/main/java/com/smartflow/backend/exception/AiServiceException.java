package com.smartflow.backend.exception;

import org.springframework.http.HttpStatus;

/** Thrown when communication with the Python AI service fails. */
public class AiServiceException extends RuntimeException {
    private final HttpStatus status;

    public AiServiceException(String message) {
        super(message);
        this.status = HttpStatus.BAD_GATEWAY;
    }

    public AiServiceException(String message, HttpStatus status) {
        super(message);
        this.status = status != null ? status : HttpStatus.BAD_GATEWAY;
    }

    public AiServiceException(String message, Throwable cause) {
        super(message, cause);
        this.status = HttpStatus.BAD_GATEWAY;
    }

    public AiServiceException(String message, HttpStatus status, Throwable cause) {
        super(message, cause);
        this.status = status != null ? status : HttpStatus.BAD_GATEWAY;
    }

    public HttpStatus getStatus() {
        return status;
    }
}
