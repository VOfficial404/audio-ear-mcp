FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md SKILL.md ./
COPY src ./src

RUN pip install --no-cache-dir .

ENV AUDIO_EAR_CACHE_DIR=/data/cache \
    AUDIO_EAR_HTTP_HOST=0.0.0.0 \
    AUDIO_EAR_HTTP_PORT=8765

VOLUME ["/data/cache"]
EXPOSE 8765

ENTRYPOINT ["audio-ear-mcp"]
CMD ["--transport", "http", "--host", "0.0.0.0", "--port", "8765"]
