# The official Home Assistant image of one exact version, plus the engine.
ARG HA_VERSION
FROM ghcr.io/home-assistant/home-assistant:${HA_VERSION}

RUN pip install --no-cache-dir --no-deps "time-machine==3.6.0"
COPY src/crashtest /opt/crashtest/crashtest
ENV PYTHONPATH=/opt/crashtest PYTHONDONTWRITEBYTECODE=1

WORKDIR /work
# Replaces the image's own start-up: Home Assistant is run by the engine only.
ENTRYPOINT ["python3", "-m", "crashtest.cli"]
