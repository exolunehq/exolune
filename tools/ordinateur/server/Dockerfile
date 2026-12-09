FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 agent
COPY tools.json hosted_agent.py room_protocol.py ./
COPY skills/ ./skills/
USER agent
CMD ["python", "hosted_agent.py", "start"]
