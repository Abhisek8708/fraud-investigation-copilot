FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt pyproject.toml README.md ./
RUN pip install -r requirements.txt

COPY src ./src
COPY app ./app
COPY eval ./eval
COPY reports ./reports
COPY .streamlit ./.streamlit
RUN pip install --no-deps -e . \
    && useradd --create-home appuser && mkdir -p data artifacts && chown -R appuser /app
USER appuser

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"

# build the seeded demo database on first start, then serve the console
CMD ["sh", "-c", "test -f data/copilot.db || python -m copilot.cli data; streamlit run app/streamlit_app.py --server.port 8501 --server.address 0.0.0.0"]
