FROM python:3.12-slim
WORKDIR /app
COPY worker_agent ./worker_agent
COPY worker.yaml ./worker.yaml
ENV PYTHONUNBUFFERED=1
# 凭据通过 -e MR_WORKER_REF / MR_WORKER_TOKEN 注入，不要打进镜像
CMD ["python", "-m", "worker_agent.main", "--config", "worker.yaml"]
