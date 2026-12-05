# Rizq web app (Phase 2). Standard library only; code, rules and data are mounted (see compose.yaml).
FROM python:3.12-slim
ENV PYTHONPATH=/opt/rizq/lib:/app
WORKDIR /app
EXPOSE 8091
CMD ["python", "/app/server.py"]
