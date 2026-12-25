FROM python:3.12-slim
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:1.0.1 /lambda-adapter /opt/extensions/lambda-adapter
RUN apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 fonts-dejavu fonts-liberation && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY cv-generator/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt flask gunicorn boto3 stripe
COPY cv-generator cv-generator
COPY webapp webapp
# Only /tmp is writable on Lambda.
ENV PORT=8000 HOME=/tmp XDG_CACHE_HOME=/tmp AWS_LWA_READINESS_CHECK_PATH=/healthz PYTHONDONTWRITEBYTECODE=1
CMD ["gunicorn", "--chdir", "webapp", "-b", "0.0.0.0:8000", "-w", "1", "--threads", "4", "app:app"]
