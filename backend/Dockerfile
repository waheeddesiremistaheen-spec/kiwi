FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# data/, downloads/, logs/ live on mounted volumes
ENV KH_DATA_DIR=/data KH_DOWNLOAD_DIR=/downloads KH_LOG_DIR=/logs \
    KH_HOST=0.0.0.0 KH_BACKEND_PORT=8000 \
    KH_SERVER_BASE_URL=http://localhost:8000 \
    KH_CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
