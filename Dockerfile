FROM python:3.12-slim

WORKDIR /app

# Copy web server and static game assets
COPY server.py /app/server.py
COPY public /app/public

ENV PORT=10000
EXPOSE 10000

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", 10000)}/health')" || exit 1

CMD ["python", "server.py"]
