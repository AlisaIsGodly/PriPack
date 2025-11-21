# File: Dockerfile
# Version: v1.6.2
FROM python:3.11-slim
WORKDIR /app

COPY pyproject.toml README.md .
RUN pip install --no-cache-dir -e ".[dev]"

COPY pripack ./pripack
COPY artifacts ./artifacts

EXPOSE 8000
CMD ["uvicorn", "pripack.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
