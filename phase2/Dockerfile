# Build from the repository root (see docker-compose.yml), since the knowledge base is in phase2_data/.
FROM python:3.12-slim
WORKDIR /srv/phase2
COPY phase2/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY phase2/backend backend
COPY phase2/frontend frontend
COPY phase2/prompts prompts
COPY phase2_data /srv/phase2_data
RUN useradd --create-home app && mkdir logs && chown app logs
USER app
EXPOSE 8000
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
