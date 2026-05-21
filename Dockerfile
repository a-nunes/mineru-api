ARG POETRY_VERSION=2.1.4

FROM nvidia/cuda:12.4.1-devel-ubuntu22.04

ARG POETRY_VERSION

ENV PYTHONUNBUFFERED=True \
    DEBIAN_FRONTEND=noninteractive \
    MINERU_MODEL_SOURCE=local \
    APP_HOME=/app

RUN apt-get update && \
    apt-get install --yes --no-install-recommends \
      curl \
      g++ \
      libgl1 \
      libglib2.0-0 \
      libgomp1 \
      libopencv-dev \
      python3 \
      python3-dev \
      python3-pip \
      tzdata && \
    rm -rf /var/lib/apt/lists/*

RUN curl -sSL https://install.python-poetry.org | POETRY_VERSION=${POETRY_VERSION} python3 -

WORKDIR $APP_HOME

COPY pyproject.toml poetry.lock ./

ENV PATH="/root/.local/bin:$APP_HOME/.venv/bin:$PATH"
RUN poetry config virtualenvs.in-project true && \
    poetry install --no-interaction --no-root && \
    rm -rf /root/.cache/pypoetry /root/.cache/pip

RUN mineru-models-download -s huggingface -m pipeline

COPY . ./

ENTRYPOINT ["python3", "-m", "app.serverless"]
