FROM python:3.12-slim

# 安裝 Docker CLI 以及 curl
RUN apt-get update && \
    apt-get install -y curl docker.io && \
    rm -rf /var/lib/apt/lists/*

# 安裝 Python 相關依賴
RUN pip install --no-cache-dir flask pymysql pandas numpy tqdm python-dotenv gunicorn

WORKDIR /code

CMD ["gunicorn", "--chdir", "/code/updater", "-w", "1", "--threads", "4", \
     "-b", "0.0.0.0:5000", "--access-logfile", "-", "app:app"]