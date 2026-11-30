FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY s2umi ./s2umi
COPY knowledge ./knowledge
RUN useradd --create-home app
USER app

CMD ["python", "-m", "s2umi"]
