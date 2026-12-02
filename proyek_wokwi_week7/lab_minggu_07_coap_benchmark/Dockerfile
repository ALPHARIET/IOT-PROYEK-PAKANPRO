FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

# iproute2 berisi perintah tc untuk netem.
RUN apt-get update \
    && apt-get install -y --no-install-recommends iproute2 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py ./
