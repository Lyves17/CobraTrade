FROM freqtradeorg/freqtrade:stable

LABEL maintainer="CobraTrade <cobratrade@example.com>"
LABEL description="CobraTrade - AI Crypto Trading Bot SaaS"

USER root

# Copy strategy
COPY user_data/strategies/CobraStrategy.py /freqtrade/user_data/strategies/

# Copy config
COPY config.json /freqtrade/user_data/config.json

# Copy CobraTrade API
COPY cobratrade_api/ /freqtrade/user_data/cobratrade_api/

# Copy entrypoint
COPY entrypoint.sh /freqtrade/entrypoint.sh
RUN chmod +x /freqtrade/entrypoint.sh

# Install additional Python dependencies for the API
RUN pip install --no-cache-dir fastapi uvicorn pyjwt pydantic web3 httpx python-dotenv

# Create logs directory
RUN mkdir -p /freqtrade/user_data/logs && chown -R ftuser:ftuser /freqtrade/user_data

USER ftuser

EXPOSE 8080 8081

ENTRYPOINT ["/freqtrade/entrypoint.sh"]
