FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/* && useradd --create-home --uid 10001 mixmaster
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py index.html guest.html ./
COPY static ./static
RUN mkdir /data && chown mixmaster /data
USER mixmaster
ENV MIXMASTER_DATA_DIR=/data PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8765
ENTRYPOINT ["python","run.py","--headless","--host","0.0.0.0"]
