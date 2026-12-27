FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 10001 /data
COPY investigate.py signals_server.py runbooks.json ./
ENV REPORT_DB=/data/reports.db PYTHONDONTWRITEBYTECODE=1
USER 10001
ENTRYPOINT ["python","investigate.py"]
CMD ["run"]
