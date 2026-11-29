"""Tool handlers. Each returns a JSON string and never raises."""

from __future__ import annotations

import base64
import json
import os
from typing import Any

from . import client

MAX_IMAGE_BYTES = 15 * 1024 * 1024
IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
OCR_MODEL = "assetfeed/assetfeed-ocr-v1"
EMBED_MODEL = "assetfeed/assetfeed-embed-v1"
RERANK_MODEL = "assetfeed/assetfeed-rerank-v1"


def _run(fn, args: dict) -> str:
    try:
        return json.dumps(fn(args or {}), ensure_ascii=False)
    except client.AssetFeedError as exc:
        return json.dumps({"error": str(exc)})
    except Exception as exc:  # noqa: BLE001 - a tool must always answer
        return json.dumps({"error": f"AssetFeed tool failed: {type(exc).__name__}: {exc}"})


def _fail(message: str) -> None:
    raise client.AssetFeedError(message)


def _check_ai_text(args: dict) -> dict[str, Any]:
    text = str(args.get("text") or "")
    if not text.strip():
        _fail("Provide the text to check.")
    body = client.post(client.DETECTOR_URL, json_body={"text": text})
    result = body.get("data")
    if not isinstance(result, dict) or "status" not in result:
        _fail("AssetFeed API returned a detector response without a result.")
    status = str(result["status"])
    if status == "too_short":
        _fail("The text is too short. The detector needs at least 50 words.")
    if status == "unsupported_language":
        _fail("The detector supports English text only.")
    if status != "ok":
        _fail(f"The detector could not score this text ({status}).")
    windows = result.get("windows") if isinstance(result.get("windows"), list) else []
    keys = ("paragraphs", "words", "score", "verdict")
    return {
        "ai_fraction": result.get("ai_fraction"),
        "unsure_fraction": result.get("unsure_fraction"),
        "verdict": result.get("verdict"),
        "words": result.get("words"),
        "segments": [{k: w.get(k) for k in keys} for w in windows if isinstance(w, dict)],
        "note": "Probabilistic estimate, not proof.",
    }


def _image_url(value: str) -> str:
    if value.startswith(("http://", "https://", "data:image/")):
        return value
    path = os.path.realpath(os.path.expanduser(value))
    try:
        if not os.path.isfile(path):
            _fail("The image path is not a regular file.")
        if os.path.getsize(path) > MAX_IMAGE_BYTES:
            _fail("The image is larger than 15 MB.")
        with open(path, "rb") as handle:
            content = handle.read(MAX_IMAGE_BYTES + 1)
    except OSError:
        _fail("Could not read the image file.")
    mime = _sniff_mime(content)
    if not mime or len(content) > MAX_IMAGE_BYTES:
        _fail("The file is not a PNG, JPEG, WebP or GIF image of at most 15 MB.")
    return f"data:{mime};base64,{base64.b64encode(content).decode('ascii')}"


def _sniff_mime(head: bytes) -> str:
    """Return the image type from magic bytes; the file name is never trusted."""
    if head.startswith(b"\x89PNG"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return ""


def _ocr_image(args: dict) -> dict[str, Any]:
    images = args.get("images")
    if isinstance(images, str):
        images = [images]
    if not isinstance(images, list) or not images or not all(isinstance(i, str) and i.strip() for i in images):
        _fail("Provide `images`: a list of 1 to 8 image URLs or file paths.")
    if len(images) > 8:
        _fail("AssetFeed OCR reads up to 8 images per request.")
    parts = [{"type": "image_url", "image_url": {"url": _image_url(i.strip())}} for i in images]
    body = client.post(
        f"{client.MODELS_URL}/chat/completions",
        json_body={"model": OCR_MODEL, "messages": [{"role": "user", "content": parts}]},
    )
    choices = body.get("choices")
    message = choices[0].get("message") if isinstance(choices, list) and choices and isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        _fail("AssetFeed API returned an OCR response without text.")
    return {"text": content}


def _embed_texts(args: dict) -> dict[str, Any]:
    texts = args.get("texts")
    if not isinstance(texts, list) or not texts or not all(isinstance(t, str) and t for t in texts):
        _fail("Provide `texts`: a list of 1 to 64 non-empty strings.")
    if len(texts) > 64:
        _fail("AssetFeed embeddings accept up to 64 texts per request.")
    dimensions = int(args.get("dimensions") or 1024)
    if dimensions not in (1024, 512, 256):
        _fail("`dimensions` must be 1024, 512 or 256.")
    input_type = args.get("input_type") or "document"
    if input_type not in ("query", "document"):
        _fail("`input_type` must be 'query' or 'document'.")
    body = client.post(
        f"{client.MODELS_URL}/embeddings",
        json_body={"model": EMBED_MODEL, "input": texts, "dimensions": dimensions, "input_type": input_type},
    )
    items = body.get("data")
    vectors = [i.get("embedding") if isinstance(i, dict) else None for i in items] if isinstance(items, list) else []
    if len(vectors) != len(texts) or not all(isinstance(v, list) for v in vectors):
        _fail("AssetFeed API returned an embeddings response that does not match the inputs.")
    return {"model": EMBED_MODEL, "dimensions": dimensions, "embeddings": vectors}


def _rerank_documents(args: dict) -> dict[str, Any]:
    query = str(args.get("query") or "").strip()
    documents = args.get("documents")
    if not query:
        _fail("Provide the `query`.")
    if not isinstance(documents, list) or not documents or not all(isinstance(d, str) for d in documents):
        _fail("Provide `documents`: a list of 1 to 100 strings.")
    if len(documents) > 100:
        _fail("AssetFeed rerank accepts up to 100 documents per request.")
    payload: dict[str, Any] = {"model": RERANK_MODEL, "query": query, "documents": documents}
    if args.get("top_n"):
        payload["top_n"] = int(args["top_n"])
    body = client.post(f"{client.MODELS_URL}/rerank", json_body=payload)
    results = body.get("results")
    if not isinstance(results, list):
        _fail("AssetFeed API returned a rerank response without a results list.")
    return {
        "results": [
            {"index": r.get("index"), "relevance_score": r.get("relevance_score")}
            for r in results
            if isinstance(r, dict)
        ]
    }


def _classify_post(args: dict) -> dict[str, Any]:
    text = str(args.get("text") or "").strip()
    if not text:
        _fail("Provide the post `text`.")
    if len(text) > 6000:
        _fail("The classifier accepts up to 6000 characters.")
    return client.post(client.CLASSIFIER_URL, multipart={"text": text})


def check_ai_text(args: dict, **kwargs) -> str:
    return _run(_check_ai_text, args)


def ocr_image(args: dict, **kwargs) -> str:
    return _run(_ocr_image, args)


def embed_texts(args: dict, **kwargs) -> str:
    return _run(_embed_texts, args)


def rerank_documents(args: dict, **kwargs) -> str:
    return _run(_rerank_documents, args)


def classify_post(args: dict, **kwargs) -> str:
    return _run(_classify_post, args)
