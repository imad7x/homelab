# songgrab: Get song share page + Soulseek download worker (see app/server.py)
FROM python:3.13-alpine
RUN apk add --no-cache ffmpeg && pip install --no-cache-dir yt-dlp mutagen pillow
COPY app /app
CMD ["python", "-u", "/app/server.py"]
