FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=8080 \
    FASTMCP_STATELESS_HTTP=true

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py .

RUN useradd --create-home --shell /usr/sbin/nologin mcpuser
USER mcpuser

EXPOSE 8080

CMD ["python", "server.py"]
