FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && useradd --system --uid 10001 qs
COPY alembic.ini .
COPY backend backend
COPY scripts/promote_admin.py scripts/promote_admin.py
USER qs
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn backend.main:application --factory --host 0.0.0.0 --port 8000 --no-proxy-headers --no-access-log"]
