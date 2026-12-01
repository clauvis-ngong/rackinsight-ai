# RackInsight AI - Gunicorn configuration
# Phase 3 deployment

# Default local listening address
bind = "127.0.0.1:8000"

# Single worker to preserve in-memory conversations
workers = 1
worker_class = "sync"
threads = 1

# Allow time for Gemini API responses
timeout = 120
graceful_timeout = 30

# Logging
accesslog = "-"
errorlog = "-"
loglevel = "info"
