FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
# Official Stockfish release, pinned by tag and checksum. The "universal" binary picks the fastest
# code path for the CPU at start-up (AVX-VNNI/BMI2/AVX2/...). Bump the tag and checksum together.
ARG STOCKFISH_TAG=sf_19
ARG STOCKFISH_SHA256=9defc0d4e55d49c65a6d042f3e571a39fcea499ade6dbe741b53b8c65e03611f
ADD --checksum=sha256:${STOCKFISH_SHA256} \
    https://github.com/official-stockfish/Stockfish/releases/download/${STOCKFISH_TAG}/stockfish-linux-x86-64-universal.tar.gz \
    /tmp/stockfish.tar.gz
RUN tar -xzf /tmp/stockfish.tar.gz -C /usr/local/bin --strip-components=1 \
        stockfish/stockfish-linux-x86-64-universal \
    && mv /usr/local/bin/stockfish-linux-x86-64-universal /usr/local/bin/stockfish \
    && rm /tmp/stockfish.tar.gz
WORKDIR /srv
COPY pyproject.toml ./
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
RUN pip install .
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health')"
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
