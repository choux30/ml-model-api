FROM python:3.12-slim
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home service && mkdir var && chown service var
COPY app app
COPY ml ml
COPY golden golden
COPY seeds seeds
USER service
EXPOSE 8000
CMD ["sh","-ec","python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
