# MinerU API Server

Fork of [neka-nat/mineru-api](https://github.com/neka-nat/mineru-api/) - API server for [MinerU](https://github.com/opendatalab/MinerU).

> **Note:** This project is a **Work In Progress (WIP)** and is designed for running MinerU on serverless platforms such as [Runpod](https://www.runpod.io/).

## Firecrawl RunPod contract

The RunPod handler accepts events shaped like:

```json
{
  "input": {
    "file_content": "<base64 PDF>",
    "filename": "document.pdf",
    "timeout": 600000,
    "created_at": 1779382800000,
    "max_pages": 1,
    "lang": "en",
    "parse_method": "auto",
    "formula_enable": true,
    "table_enable": true
  }
}
```

Successful responses preserve the Firecrawl contract:

```json
{
  "markdown": "...",
  "status": "SUCCESS"
}
```

Failures return:

```json
{
  "error": "...",
  "status": "ERROR"
}
```

Timeouts return `status: "TIMEOUT"`.

## v0.2.1 MinerU upgrade

`v0.2.1` pins `mineru[pipeline]==3.1.15` and uses a CUDA 12.4 base image with Torch 2.6.0 for compatibility with RunPod hosts whose drivers do not satisfy CUDA 12.8 containers. It invokes the official `mineru` CLI with the local `pipeline` backend instead of importing MinerU internals from the 2.x implementation. Pipeline models are downloaded during image build with:

```bash
mineru-models-download -s huggingface -m pipeline
```

The production image tag is:

```bash
docker.io/anunes2001/mineru-api:v0.2.1
```

Rollback image:

```bash
docker.io/anunes2001/mineru-api:v0.1.0
```

Do not deploy `docker.io/anunes2001/mineru-api:v0.2.0` on RunPod hosts whose NVIDIA driver does not satisfy CUDA 12.8; use `v0.2.1` instead.

## Local validation

Build:

```bash
docker build --platform linux/amd64 -t docker.io/anunes2001/mineru-api:v0.2.1 .
```

Run a handler smoke test from inside the image:

```bash
docker run --rm -i --entrypoint python3 docker.io/anunes2001/mineru-api:v0.2.1 - <<'PY'
import asyncio, base64, io, json, time
from reportlab.pdfgen import canvas
from app.serverless import handler

buf = io.BytesIO()
c = canvas.Canvas(buf)
c.drawString(72, 720, 'Firecrawl MinerU v0.2.1 local validation')
c.drawString(72, 700, 'This is a small one page PDF for markdown extraction.')
c.save()

event = {
    'input': {
        'file_content': base64.b64encode(buf.getvalue()).decode('ascii'),
        'filename': 'local-validation.pdf',
        'timeout': 600000,
        'created_at': int(time.time() * 1000),
        'max_pages': 1,
        'lang': 'en',
        'parse_method': 'auto',
        'formula_enable': False,
        'table_enable': False,
    }
}
print(json.dumps(asyncio.run(handler(event)), ensure_ascii=False))
PY
```

## RunPod update

Update the existing Serverless Endpoint image from `docker.io/anunes2001/mineru-api:v0.1.0` to `docker.io/anunes2001/mineru-api:v0.2.1`. Keep the same endpoint ID and environment variables so Firecrawl does not need changes.

If the new image fails validation, roll back the endpoint image to `docker.io/anunes2001/mineru-api:v0.1.0`.

## Upstream version note

The official GitHub release tag `mineru-3.1.15-released` was published on 2026-05-19. PyPI publishes `mineru==3.1.15`, and the built image reports `mineru, version 3.1.15`.
