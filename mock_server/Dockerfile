FROM python:3.12-slim

WORKDIR /app

COPY mock_server/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY data /app/data
COPY mock_server /app/mock_server

ENV PYTHONPATH=/app
ENV DEALS_PATH=/app/data/deals.json
ENV MCP_HOST=0.0.0.0
ENV MCP_PORT=8001

EXPOSE 8001

CMD ["python", "-m", "mock_server.server"]
