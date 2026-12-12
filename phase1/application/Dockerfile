FROM python:3.12-slim
WORKDIR /app
COPY phase1/application/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --default-timeout=300 --retries=10 -r requirements.txt
COPY phase1/application/app /app/app
COPY phase2 /app/phase2
ENV PYTHONPATH=/app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
