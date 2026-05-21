import asyncio
import base64
import os
import shutil
import tempfile
import time
from pathlib import Path

import runpod


class TimeoutError(Exception):
    pass


VALID_PARSE_METHODS = {"auto", "txt", "ocr"}
VALID_LANGS = {
    "ch",
    "ch_server",
    "ch_lite",
    "en",
    "korean",
    "japan",
    "chinese_cht",
    "ta",
    "te",
    "ka",
    "th",
    "el",
    "latin",
    "arabic",
    "east_slavic",
    "cyrillic",
    "devanagari",
}


def _coerce_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
    raise ValueError("expected a boolean value")


def _safe_pdf_name(filename):
    name = Path(filename or "document.pdf").name
    if not name.lower().endswith(".pdf"):
        raise ValueError("Only PDF files supported")
    return name or "document.pdf"


def _find_markdown(output_dir, stem):
    candidates = list(output_dir.rglob("*.md"))
    if not candidates:
        raise RuntimeError("MinerU produced no markdown output")

    def score(path):
        return (
            path.stem == stem,
            "auto" in path.parts or "ocr" in path.parts or "txt" in path.parts,
            path.stat().st_size,
        )

    return max(candidates, key=score).read_text(encoding="utf-8")


async def _run_mineru_cli(args, timeout_seconds):
    env = os.environ.copy()
    env.setdefault("MINERU_MODEL_SOURCE", "local")

    process = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )

    try:
        if timeout_seconds and timeout_seconds > 0:
            stdout, stderr = await asyncio.wait_for(
                process.communicate(), timeout=timeout_seconds
            )
        else:
            stdout, stderr = await process.communicate()
    except asyncio.TimeoutError:
        process.kill()
        await process.communicate()
        raise TimeoutError(f"PDF processing timed out after {timeout_seconds:.1f} seconds")

    if process.returncode != 0:
        stderr_text = stderr.decode("utf-8", errors="replace").strip()
        stdout_text = stdout.decode("utf-8", errors="replace").strip()
        detail = stderr_text or stdout_text or f"exit code {process.returncode}"
        raise RuntimeError(f"MinerU CLI failed: {detail[-4000:]}")


def _build_mineru_args(input_path, output_dir, lang, parse_method, formula_enable, table_enable, max_pages):
    mineru_bin = shutil.which("mineru")
    if not mineru_bin:
        raise RuntimeError("mineru CLI was not found in PATH")

    args = [
        mineru_bin,
        "-p",
        str(input_path),
        "-o",
        str(output_dir),
        "--backend",
        "pipeline",
        "--method",
        parse_method,
        "--lang",
        lang,
        "--formula",
        str(formula_enable).lower(),
        "--table",
        str(table_enable).lower(),
        "--start",
        "0",
    ]

    if max_pages is not None:
        args.extend(["--end", str(max_pages - 1)])

    return args


async def async_convert_to_markdown(
    pdf_bytes,
    timeout_seconds=None,
    filename="document.pdf",
    lang="en",
    parse_method="auto",
    formula_enable=True,
    table_enable=True,
    max_pages=None,
):
    if parse_method not in VALID_PARSE_METHODS:
        raise ValueError("parse_method must be one of: auto, txt, ocr")
    if lang not in VALID_LANGS:
        raise ValueError(f"Unsupported lang: {lang}")

    safe_name = _safe_pdf_name(filename)

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        input_path = temp_path / safe_name
        output_dir = temp_path / "output"
        input_path.write_bytes(pdf_bytes)

        args = _build_mineru_args(
            input_path,
            output_dir,
            lang,
            parse_method,
            formula_enable,
            table_enable,
            max_pages,
        )
        await _run_mineru_cli(args, timeout_seconds)
        return _find_markdown(output_dir, input_path.stem)


async def handler(event):
    try:
        input_data = event.get("input", {})
        base64_content = input_data.get("file_content")
        filename = input_data.get("filename")
        timeout = input_data.get("timeout")
        created_at = input_data.get("created_at")
        max_pages = input_data.get("max_pages")
        lang = input_data.get("lang", "en")
        parse_method = input_data.get("parse_method", "auto")

        try:
            formula_enable = _coerce_bool(input_data.get("formula_enable", True))
            table_enable = _coerce_bool(input_data.get("table_enable", True))
        except ValueError as exc:
            return {"error": str(exc), "status": "ERROR"}

        timeout_seconds = None
        if timeout:
            timeout_seconds = int(timeout) / 1000
            if created_at:
                elapsed = time.time() - (int(created_at) / 1000)
                if elapsed >= timeout_seconds:
                    return {"error": "Request timed out before processing", "status": "TIMEOUT"}
                timeout_seconds = max(0, timeout_seconds - elapsed)
                if timeout_seconds < 1:
                    return {"error": "Insufficient time remaining", "status": "TIMEOUT"}

        if not base64_content or not filename:
            return {"error": "Missing file_content or filename", "status": "ERROR"}

        try:
            _safe_pdf_name(filename)
        except ValueError as exc:
            return {"error": str(exc), "status": "ERROR"}

        if max_pages is not None:
            try:
                max_pages = int(max_pages)
                if max_pages <= 0:
                    return {"error": "max_pages must be a positive integer", "status": "ERROR"}
            except Exception:
                return {"error": "Invalid max_pages; must be an integer", "status": "ERROR"}

        pdf_bytes = base64.b64decode(base64_content)

        md_content = await async_convert_to_markdown(
            pdf_bytes=pdf_bytes,
            timeout_seconds=timeout_seconds,
            filename=filename,
            lang=lang,
            parse_method=parse_method,
            formula_enable=formula_enable,
            table_enable=table_enable,
            max_pages=max_pages,
        )

        return {"markdown": md_content, "status": "SUCCESS"}

    except TimeoutError as exc:
        return {"error": str(exc), "status": "TIMEOUT"}
    except Exception as exc:
        return {"error": str(exc), "status": "ERROR"}


if __name__ == "__main__":
    print("Starting RunPod serverless handler...")
    print("MinerU models are expected to be available from the local image cache.")
    runpod.serverless.start({"handler": handler})
