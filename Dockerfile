FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_SYSTEM_PYTHON=1

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml README.md ./
COPY core ./core
COPY database ./database
COPY backend ./backend
COPY frontend ./frontend
COPY integrations ./integrations
COPY data ./data
COPY scripts ./scripts
COPY alembic.ini ./
COPY .streamlit ./.streamlit

RUN uv pip install --system --no-cache .

EXPOSE 8501 8000

CMD ["streamlit", "run", "frontend/app.py", "--server.port=8501", "--server.address=0.0.0.0"]

