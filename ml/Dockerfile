FROM python:3.11-slim-bookworm

RUN pip install --no-cache-dir \
    "mlflow>=3.0,<4.0" \
    "SQLAlchemy>=2.0.38,<2.1" \
    psycopg2-binary==2.9.10

EXPOSE 5000

CMD ["mlflow", "server", "--host", "0.0.0.0", "--port", "5000"]
