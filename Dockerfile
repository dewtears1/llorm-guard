FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY llorm_guard ./llorm_guard
RUN pip install --no-cache-dir .
ENTRYPOINT ["llorm-guard-mcp"]
