# AgroPulse-AI Hardened Multi-Worker Backend Container
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    UVICORN_WORKERS=2

RUN groupadd --system agropulse && useradd --system --gid agropulse --create-home agropulse

WORKDIR /app/backend

COPY backend/requirements.txt ./requirements.txt
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY backend/ ./

RUN chown -R agropulse:agropulse /app
USER agropulse

EXPOSE 8000

# --no-proxy-headers preserves true peer TCP IP so FastAPI TRUSTED_PROXY_CIDRS strictly governs forwarding headers.
CMD ["sh", "-c", "python -m uvicorn main:app --host 0.0.0.0 --port 8000 --workers ${UVICORN_WORKERS:-2} --no-proxy-headers"]
