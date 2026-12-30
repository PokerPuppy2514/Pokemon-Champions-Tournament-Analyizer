FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

ENV PATH="/opt/venv/bin:$PATH"

COPY tournament_usage_app.py .
COPY tournament_usage_app.html .

EXPOSE 8000
CMD ["python", "tournament_usage_app.py"]
