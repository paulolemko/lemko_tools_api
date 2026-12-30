# Linux amd64, Python 3.12.16 (bookworm builder, slim-trixie runtime).
FROM docker.io/library/python@sha256:b22e52bebdec5808415a214c52d9d46018095cdd48f998fb547ff481e5c8bbba AS builder
WORKDIR /work
RUN chown 16512:16512 /work
COPY requirements-prod.txt ./
COPY runtime/build.py runtime/linux-amd64.json runtime/
ENV HOME=/work PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 16512:16512
RUN python -IB runtime/build.py check && python -IB runtime/build.py fetch
RUN --network=none python -IB runtime/build.py build

FROM docker.io/library/python@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
RUN apt-get -o Acquire::Retries=2 update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates tzdata git libsndfile1 libgomp1 ffmpeg espeak-ng espeak-ng-espeak && \
    apt-get clean && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MORPHOLOGY_STRUCTURE_FILE=/app/morphology_structure_pl_lem_eng/morphology_structure_lem01.json
RUN --network=none --mount=type=bind,from=builder,source=/work/wheels,target=/mnt/wheels,ro \
    python -m pip install --no-index --no-deps --require-hashes --no-compile \
      --only-binary=:all: --find-links=/mnt/wheels -r /mnt/wheels/requirements.lock \
    && python -m pip check
COPY --from=builder /work/nltk/ /usr/local/share/nltk_data/
RUN --network=none mkdir -p /app/psql_dump /app/scripts /app/docs/structured_rules /app/models /app/logs /app/vocab_json /app/morphology_structure_pl_lem_eng \
    && python -c "from nltk.tokenize import word_tokenize; assert len(word_tokenize('Hello there.')) == 3"
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "--app-dir", "/app/scripts", "app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-proxy-headers"]
