FROM python:3.12-slim
WORKDIR /srv
RUN pip install --no-cache-dir fastapi==0.115.6 uvicorn==0.34.0 httpx==0.28.1
COPY *.py ./
CMD ["uvicorn", "proxy:app", "--host", "0.0.0.0", "--port", "7070"]
