# UI-only deployment image. The trace replay server reads JSONL files baked
# into the image — no LLM keys, no Chroma index, no vector deps needed.
#
# Two-stage build: builder installs deps to a wheel cache, final image copies
# only the resolved site-packages. Keeps the image small.

FROM python:3.11-slim AS builder
WORKDIR /build
RUN pip install --no-cache-dir --upgrade pip
COPY pyproject.toml ./
COPY src/brain/__init__.py ./src/brain/__init__.py
# Install only the runtime deps the UI needs. Keeps the image tiny and
# avoids pulling chromadb/openai/langgraph into a read-only viewer.
RUN pip install --no-cache-dir \
      "fastapi>=0.115.0" \
      "uvicorn[standard]>=0.32.0" \
      "pydantic>=2.9.0" \
      "pydantic-settings>=2.6.0" \
      "python-dotenv>=1.0.1"

FROM python:3.11-slim
WORKDIR /app
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Source + curated demo traces
COPY src ./src
COPY demo ./demo
COPY docs ./docs

ENV PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    BRAIN_DEMO_MODE=1 \
    BRAIN_TRACE_DIR=/app/demo/traces \
    BRAIN_DATA_DIR=/tmp/brain-data \
    BRAIN_VECTOR_DIR=/tmp/brain-vec

EXPOSE 8000
CMD ["uvicorn", "brain.ui.server:app", "--host", "0.0.0.0", "--port", "8000"]
