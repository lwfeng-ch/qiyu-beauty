FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY apps/api /app/apps/api
COPY acceptance /app/acceptance
COPY contracts /app/contracts
WORKDIR /app/apps/api
RUN pip install --no-cache-dir -r requirements.lock
EXPOSE 8000
CMD ["sh", "/app/apps/api/entrypoint.sh"]
