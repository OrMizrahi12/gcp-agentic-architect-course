FROM python:3.13-slim

WORKDIR /app

# Install pinned ADK 2.15.1 runtime before copying application code
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Numeric UID 10001 satisfies Kubernetes Restricted PSS runAsNonRoot
RUN adduser --disabled-password --gecos "" --uid 10001 kestrel \
    && chown -R 10001:10001 /app

COPY kestrel_dispatch ./kestrel_dispatch
COPY main.py .

USER 10001:10001
ENV PORT=8080
EXPOSE 8080

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
