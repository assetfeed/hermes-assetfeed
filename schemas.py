"""Tool schemas: what the model reads."""

CHECK_AI_TEXT = {
    "name": "assetfeed_check_ai_text",
    "description": (
        "Estimate the share of an English text that reads as AI-written, with a verdict and per-segment scores. "
        "Needs at least 50 words. The result is a probabilistic estimate, not proof."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "English text of 50 words or more. Each line is scored as a paragraph."},
        },
        "required": ["text"],
    },
}

OCR_IMAGE = {
    "name": "assetfeed_ocr_image",
    "description": (
        "Read the text in images with the AssetFeed OCR model. Accepts up to 8 images, "
        "each an http(s) URL or a local PNG, JPEG, WebP or GIF file of at most 15 MB."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "images": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Image URLs or local file paths.",
            },
        },
        "required": ["images"],
    },
}

EMBED_TEXTS = {
    "name": "assetfeed_embed_texts",
    "description": (
        "Create embedding vectors for texts with the AssetFeed embedding model. "
        "Accepts up to 64 texts. Use input_type 'query' for search queries and 'document' for the texts searched."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "texts": {"type": "array", "items": {"type": "string"}, "description": "Texts to embed."},
            "dimensions": {"type": "integer", "enum": [1024, 512, 256], "description": "Vector size. Default 1024."},
            "input_type": {"type": "string", "enum": ["query", "document"], "description": "Default 'document'."},
        },
        "required": ["texts"],
    },
}

RERANK_DOCUMENTS = {
    "name": "assetfeed_rerank_documents",
    "description": (
        "Rank documents by relevance to a query with the AssetFeed rerank model. "
        "Accepts up to 100 documents. Returns each document's index and relevance score, best first."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "The query to rank the documents against."},
            "documents": {"type": "array", "items": {"type": "string"}, "description": "Documents to rank."},
            "top_n": {"type": "integer", "description": "Return only the best N documents."},
        },
        "required": ["query", "documents"],
    },
}

CLASSIFY_POST = {
    "name": "assetfeed_classify_post",
    "description": (
        "Classify a finance post with the AssetFeed classifier: content type, promo type, asset classes, "
        "event type, direction and entities. Up to 6000 characters. The API allows 20 requests per minute."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "The post text."},
        },
        "required": ["text"],
    },
}
