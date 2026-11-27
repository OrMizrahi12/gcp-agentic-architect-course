FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN adduser --disabled-password --gecos "" kestrel && \
    chown -R kestrel:kestrel /app

COPY --chown=kestrel:kestrel kestrel_dispatch ./kestrel_dispatch
COPY --chown=kestrel:kestrel main.py ./main.py

USER kestrel
EXPOSE 8080

# Exec form ensures Python (PID 1) receives SIGTERM directly on shutdown.
CMD ["python", "main.py"]
