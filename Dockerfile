FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY apps/server/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY apps/server/*.py apps/server/panel.* ./
RUN python dictation.py
COPY apps/server/migrations/ migrations/
COPY apps/web/dist/ dist/
ENV PYTHONDONTWRITEBYTECODE=1 KIKU_DATA=/data
EXPOSE 5174
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","5174","--no-access-log"]
