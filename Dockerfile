FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIPELINE_DATA_DIR=/app/data

COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir .

COPY transform ./transform
COPY scripts ./scripts

VOLUME ["/app/data"]
ENTRYPOINT ["python", "-m", "energy_pipeline.flow"]
CMD ["--days", "3"]
