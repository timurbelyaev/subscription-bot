# ── Stage 1: build miniapp ──────────────────────────────────────────────────
FROM node:22-alpine AS miniapp-build
WORKDIR /build
COPY miniapp/package.json miniapp/package-lock.json* ./
RUN npm install
COPY miniapp/ ./
RUN npm run build

# ── Stage 2: build admin panel ──────────────────────────────────────────────
FROM node:22-alpine AS admin-build
WORKDIR /build
COPY admin/package.json admin/package-lock.json* ./
RUN npm install
COPY admin/ ./
RUN npm run build

# ── Stage 3: Python app ─────────────────────────────────────────────────────
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
COPY --from=miniapp-build /build/dist miniapp/dist
COPY --from=admin-build /build/dist admin/dist

CMD ["python", "-m", "app.main"]
