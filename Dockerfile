FROM freqtradeorg/freqtrade:stable

# Labels for Render
LABEL maintainer="CobraTrade <cobratrade@example.com>"
LABEL description="CobraTrade - AI Crypto Trading Bot SaaS"

# Switch to root for file operations
USER root

# Copy strategy
COPY user_data/strategies/CobraStrategy.py /freqtrade/user_data/strategies/

# Copy config
COPY config.json /freqtrade/user_data/config.json

# Copy CobraTrade API
COPY cobratrade_api/ /freqtrade/user_data/cobratrade_api/

# Copy frontend
COPY cobratrade_api/frontend/ /freqtrade/user_data/cobratrade_api/frontend/

# Install additional Python dependencies for the API
RUN pip install --no-cache-dir fastapi uvicorn pyjwt pydantic

# Create logs directory
RUN mkdir -p /freqtrade/user_data/logs

# Switch back to ftuser
USER ftuser

# Expose ports: 8080 (Freqtrade API) + 8081 (CobraTrade API)
EXPOSE 8080 8081

# Default command: run both bot and API
CMD ["bash", "-c", "freqtrade trade --config /freqtrade/user_data/config.json --strategy CobraStrategy --db-url sqlite:////freqtrade/user_data/tradesv3.sqlite --logfile /freqtrade/user_data/logs/cobratrade.log & cd /freqtrade/user_data/cobratrade_api && python -m uvicorn main:app --host 0.0.0.0 --port 8081 & wait"]
