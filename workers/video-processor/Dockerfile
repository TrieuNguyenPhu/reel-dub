# ReelDub Batch worker image (Python 3.12 + FFmpeg).
# Built and pushed by GitHub Actions; Batch pulls from ECR.

FROM python:3.12-slim-bookworm AS runtime

RUN apt-get update \
  && apt-get install -y --no-install-recommends ffmpeg \
  && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.7.12 /uv /usr/local/bin/uv

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY src ./src

RUN uv sync --frozen --no-dev --no-editable \
  && useradd --create-home --uid 10001 appuser \
  && chown -R appuser:appuser /app

USER appuser

ENV PATH="/app/.venv/bin:${PATH}" \
  PYTHONUNBUFFERED=1 \
  FFMPEG_PATH=ffmpeg \
  FFPROBE_PATH=ffprobe

ENTRYPOINT ["video-processor-batch"]
