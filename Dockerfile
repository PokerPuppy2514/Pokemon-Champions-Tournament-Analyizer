FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

ENV PATH="/opt/venv/bin:$PATH"

COPY scrape_teams.py .
COPY scrape_victoryroad.py .
COPY group_victoryroad_teams.py .

ENTRYPOINT ["python", "scrape_teams.py"]
CMD ["--tournament", "452", "--limit", "50", "--output-dir", "/output"]
