# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.8.15 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never
WORKDIR /app
ARG HAKI_WITH_GAN=0
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-editable --no-install-project \
    --extra ml --extra observed --extra web --extra storage \
    $(if [ "$HAKI_WITH_GAN" = "1" ]; then printf '%s' '--extra gan'; fi)
COPY src/ src/
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-editable \
    --extra ml --extra observed --extra web --extra storage \
    $(if [ "$HAKI_WITH_GAN" = "1" ]; then printf '%s' '--extra gan'; fi)

FROM python:3.12-slim-bookworm
RUN groupadd -g 10001 haki && useradd --system -u 10001 -g haki haki && \
    install -d -o haki -g haki /var/lib/haki
COPY --from=build /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" HAKI_STATE_DIR=/var/lib/haki PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 AWS_EC2_METADATA_DISABLED=true
USER 10001:10001
WORKDIR /var/lib/haki
EXPOSE 8765
ENTRYPOINT ["haki-africa"]
CMD ["serve", "--host", "0.0.0.0"]
