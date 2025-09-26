# Multi-stage Dockerfile for AI-Native Cloud Spend Analytics
FROM python:3.9-slim as base

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PORT=8000

# Create app user
RUN groupadd -r appgroup && useradd -r -g appgroup appuser

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    curl \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Set work directory
WORKDIR /app

# Copy requirements first for better caching
COPY requirements*.txt ./

# Install Python dependencies
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Development stage
FROM base as development
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY . .
RUN chown -R appuser:appgroup /app
USER appuser
CMD ["python", "main_api.py"]

# Production stage  
FROM base as production

# Copy application code
COPY rag_system.py main_api.py data_generator.py ./
COPY data/ ./data/
COPY logs/ ./logs/
COPY chroma_db/ ./chroma_db/

# Create necessary directories and set permissions
RUN mkdir -p /app/data /app/logs /app/chroma_db /app/reports && \
    chown -R appuser:appgroup /app

# Switch to non-root user
USER appuser

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:${PORT}/health || exit 1

# Expose port
EXPOSE $PORT

# Run application
CMD ["python", "main_api.py"]