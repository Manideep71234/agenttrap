FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir pytest==9.2.0 hypothesis==6.170.27 freezegun

WORKDIR /app
RUN git clone https://github.com/pallets/itsdangerous.git /app \
    && git checkout --force 672971d66a2ef9f85151e53283113f33d642dabd \
    && pip install --no-cache-dir --no-deps -e .
