FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY pricer/ ./pricer/
COPY worker.py .
ENTRYPOINT ["python", "worker.py"]