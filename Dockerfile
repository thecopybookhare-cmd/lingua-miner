# syntax=docker/dockerfile:1
# LinguaMiner in a container: the web server, without the desktop window.
# Opened in the host's browser (http://localhost:8977). The library, the queued
# cards and the downloaded models live in /data.

# Only the dependency list, with the exact versions of uv.lock: the same
# combination that passed the tests. Copying pyproject.toml at the end, not here,
# keeps a version number change from reinstalling 2 GB and eleven models.
FROM python:3.12-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock /src/
RUN cd /src && uv export --frozen --no-dev --no-emit-project --no-hashes -o /requirements.txt

FROM python:3.12-slim

LABEL org.opencontainers.image.source="https://github.com/thecopybookhare-cmd/lingua-miner" \
      org.opencontainers.image.description="Turn the videos you watch into Anki flashcards — offline, 12 languages" \
      org.opencontainers.image.licenses="MIT"

# system ffmpeg (media.py prefers it to the downloadable static binary) and
# espeak-ng for the phonetic transcription of words
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg espeak-ng \
 && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv

WORKDIR /app

# dependencies before the code: touching the app doesn't reinstall them
COPY --from=deps /requirements.txt ./
RUN uv pip install --system --no-cache -r requirements.txt

# The spaCy models are Python packages. Downloaded at run time they would be lost
# on recreating the container, and the first-run wizard doesn't warn when they are
# missing: the app would fall back to the regex tokenizer without saying anything.
# They go inside the image. (Cantonese uses the Chinese one.)
RUN for m in ca_core_news_sm fr_core_news_sm en_core_web_sm es_core_news_sm de_core_news_sm \
             pt_core_news_sm it_core_news_sm ru_core_news_sm nl_core_news_sm \
             zh_core_web_sm ja_core_news_sm ko_core_news_sm; do \
      python -m spacy download "$m" || exit 1; \
    done \
 && rm -rf /root/.cache

# pyproject.toml at the end: diagnostics.py reads the version from there
COPY pyproject.toml ./
COPY app ./app
COPY static ./static

RUN useradd --create-home --uid 1000 linguaminer \
 && mkdir -p /data && chown linguaminer:linguaminer /data
USER linguaminer

# LINGUAMINER_ANKI_HOST: Anki runs on the host, not in here.
# LINGUAMINER_TRUST_ALL_CLIENTS: the browser arrives from Docker's gateway, not
# from 127.0.0.1; the access control is the published port.
ENV PYTHONUNBUFFERED=1 \
    LINGUAMINER_DIR=/data \
    LINGUAMINER_ANKI_HOST=host.docker.internal \
    LINGUAMINER_TRUST_ALL_CLIENTS=1

VOLUME /data
EXPOSE 8977

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8977/api/health', timeout=4)"

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8977"]
