FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py server.py server-mcp.py ai.py bot.py LiarDice.py ./
COPY static ./static

ENV PORT=31524
ENV LIARDICE_MCP_PORT=31527
ENV LIARDICE_MCP_HOST=0.0.0.0
ENV LIARDICE_USE_HTTPS=false
ENV LIARDICE_API_CA_BUNDLE=false

EXPOSE 31524 31527

CMD ["python", "app.py"]
