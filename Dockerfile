# HTTP-mode image for running behind an MCP gateway. The build stage uses the uv image that scripts/verify.sh runs;
# the runtime stage is the same Debian/Python base without uv.
FROM ghcr.io/astral-sh/uv:0.12.4-python3.12-trixie-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0 UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.12-slim-trixie
COPY --from=build /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 65532:65532
EXPOSE 8090
ENTRYPOINT ["pocket-id-mcp"]
CMD ["--http", ":8090"]
