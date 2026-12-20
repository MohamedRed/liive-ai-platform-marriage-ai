# syntax=docker/dockerfile:1
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN adduser --disabled-password --gecos "" --uid 10001 appuser
WORKDIR /home/appuser

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check

USER appuser
COPY main.py counselor.py interview.py agent_instructions.txt question_bank.txt ./
RUN python -m livekit.agents download-files
CMD ["python", "main.py", "start"]
