"""AssetFeed tools for Hermes Agent."""

from . import schemas, tools

_TOOLS = (
    (schemas.CHECK_AI_TEXT, tools.check_ai_text),
    (schemas.OCR_IMAGE, tools.ocr_image),
    (schemas.EMBED_TEXTS, tools.embed_texts),
    (schemas.RERANK_DOCUMENTS, tools.rerank_documents),
    (schemas.CLASSIFY_POST, tools.classify_post),
)


def register(ctx):
    for schema, handler in _TOOLS:
        ctx.register_tool(name=schema["name"], toolset="assetfeed", schema=schema, handler=handler)
