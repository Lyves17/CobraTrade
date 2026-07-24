FROM python:3.12-slim

LABEL maintainer="CobraTrade"
LABEL description="CobraTrade - Automated Crypto Trading Platform"

# Install system dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    build-essential \
    libssl-dev \
    libffi-dev \
    gcc \
    gfortran \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create app directory
WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create directories
RUN mkdir -p /app/user_data/logs

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV DRY_RUN=true
ENV TRADE_INTERVAL=300
ENV STAKE_AMOUNT=30
ENV PORT=8081
ENV EXCHANGE=kucoin

EXPOSE 8081

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:8081/ || exit 1

# Run the worker (API + Trading Engine)
CMD ["python", "worker.py"]
