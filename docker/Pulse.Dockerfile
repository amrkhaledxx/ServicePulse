FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY docker/pulse-requirements.txt /tmp/requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/requirements.txt
COPY backend/ ./backend/
COPY frontend/ ./frontend/
COPY docker/prepare.py .
USER 10001:10001
CMD ["sh", "-c", "python prepare.py && exec python -m uvicorn backend.main:app --host 0.0.0.0 --port 8001 --ws wsproto --workers 1"]
