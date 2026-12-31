# The official Home Assistant image of one exact version, plus the engine and the interface.
ARG HA_VERSION
FROM node:22-alpine AS ui
WORKDIR /build/ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci
COPY ui/ ./
RUN mkdir -p ../src/crashtest && npm run build

FROM ghcr.io/home-assistant/home-assistant:${HA_VERSION}
LABEL org.opencontainers.image.source=https://github.com/mmornati/crashtest-home \
      org.opencontainers.image.licenses=Apache-2.0
RUN pip install --no-cache-dir --no-deps "time-machine==3.6.0"
COPY src/crashtest /opt/crashtest/crashtest
COPY --from=ui /build/src/crashtest/ui /opt/crashtest/crashtest/ui
ENV PYTHONPATH=/opt/crashtest PYTHONDONTWRITEBYTECODE=1

WORKDIR /work
EXPOSE 8321
# Replaces the image's own start-up: Home Assistant is run by the engine only.
ENTRYPOINT ["python3", "-m", "crashtest.cli"]
