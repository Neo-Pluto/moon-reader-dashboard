FROM python:3.12-slim

# The application only uses the Python standard library, so there is nothing
# to pip install.  That keeps the image small and makes offline builds easy.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MR_DATA_DIR=/data \
    MR_HOST=0.0.0.0 \
    MR_PORT=8080 \
    TZ=Asia/Shanghai

WORKDIR /app

COPY app ./app
COPY static ./static
COPY run.py ./

RUN mkdir -p /data/covers /data/backups /data/tmp

VOLUME ["/data"]
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=3).status==200 else 1)"

CMD ["python", "run.py"]
