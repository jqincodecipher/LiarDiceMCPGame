FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py server.py server-mcp.py ai.py bot.py LiarDice.py ./
COPY static ./static

ENV PORT=7860
ENV LIARDICE_USE_HTTPS=false
ENV LIARDICE_API_URL=http://127.0.0.1:7860
ENV LIARDICE_API_CA_BUNDLE=false

EXPOSE 7860

CMD ["python", "app.py"]
