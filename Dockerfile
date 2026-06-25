ARG UBUNTU_IMAGE=ubuntu:24.04
FROM ${UBUNTU_IMAGE}

LABEL org.opencontainers.image.title="Simple Linear FEA Ubuntu CLI" \
      org.opencontainers.image.description="Minimal 2D linear static FEA solver for Ubuntu containers" \
      org.opencontainers.image.source="https://github.com/xkanakani/simple-linear-fea"

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY simple_linear_fea.py /app/simple_linear_fea.py
COPY examples /app/examples
COPY tests /app/tests

ENTRYPOINT ["python3", "/app/simple_linear_fea.py"]
CMD ["--help"]
