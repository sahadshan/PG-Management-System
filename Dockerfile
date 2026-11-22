FROM python:3.11-slim

WORKDIR /app

# Copy application source
COPY . /app

# Default environment variables
ENV PYTHONUNBUFFERED=1
ENV PORT=8080

EXPOSE 8080

CMD ["python", "run.py"]
