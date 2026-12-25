FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 fonts-dejavu fonts-liberation
WORKDIR /app
COPY cv-generator/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt flask gunicorn
COPY cv-generator cv-generator
COPY webapp webapp
USER nobody
CMD ["gunicorn", "--chdir", "webapp", "-b", "0.0.0.0:8000", "-w", "2", "app:app"]
