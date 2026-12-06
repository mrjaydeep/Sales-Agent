FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY qualification.py pipeline.py signup.py learn.html autonomy.py campaigns.py postgres_store.py daily.py app.py dashboard.html runner.py ./
RUN mkdir -p /data && useradd -m growth && chown -R growth:growth /data /app
USER growth
ENV GROWTH_DB=/data/growth.db
EXPOSE 8008
CMD ["uvicorn","app:app","--host","0.0.0.0","--port","8008","--workers","1"]
