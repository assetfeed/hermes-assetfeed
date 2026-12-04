# AssetFeed for Hermes Agent

Five tools that call the AssetFeed API from a Hermes agent.

| Tool | What it does | Model page |
|---|---|---|
| `assetfeed_check_ai_text` | Estimates the AI-written share of an English text of 50 words or more. A probabilistic estimate, not proof. | [https://assetfeed.com/ai-content-detector](https://assetfeed.com/ai-content-detector?utm_source=hermes-assetfeed&utm_medium=readme) |
| `assetfeed_ocr_image` | Reads the text in up to 8 images (URL or local file, PNG, JPEG, WebP or GIF, 15 MB each). | [https://assetfeed.com/models/ocr](https://assetfeed.com/models/ocr?utm_source=hermes-assetfeed&utm_medium=readme) |
| `assetfeed_embed_texts` | Creates embeddings for up to 64 texts (1024, 512 or 256 dimensions). | [https://assetfeed.com/models/embeddings](https://assetfeed.com/models/embeddings?utm_source=hermes-assetfeed&utm_medium=readme) |
| `assetfeed_rerank_documents` | Ranks up to 100 documents against a query. | [https://assetfeed.com/models/reranker](https://assetfeed.com/models/reranker?utm_source=hermes-assetfeed&utm_medium=readme) |
| `assetfeed_classify_post` | Classifies a finance post of up to 6000 characters (20 requests per minute). | [https://assetfeed.com/models/classifier](https://assetfeed.com/models/classifier?utm_source=hermes-assetfeed&utm_medium=readme) |

The models can be tried in the browser at [https://assetfeed.com/models](https://assetfeed.com/models?utm_source=hermes-assetfeed&utm_medium=readme).

## Install

```
hermes plugins install assetfeed
```

Set `ASSETFEED_API_KEY` to a key from [https://assetfeed.com/api-keys](https://assetfeed.com/api-keys?utm_source=hermes-assetfeed&utm_medium=readme). Free accounts get 100 credits a month; see [https://assetfeed.com/pricing](https://assetfeed.com/pricing?utm_source=hermes-assetfeed&utm_medium=readme).

## Disclosure

- Every tool call sends its input to `https://api.assetfeed.com` with your API key. Nothing else is sent, and the plugin keeps no state and writes no files.
- `assetfeed_ocr_image` reads the local image files you or the agent name and sends their content to the API.
- Data handling follows [https://assetfeed.com/inference-data-policy](https://assetfeed.com/inference-data-policy?utm_source=hermes-assetfeed&utm_medium=readme). OCR, embeddings and rerank requests paid with free-plan credits may be stored for up to 24 months and used to train AssetFeed models (section 3). AI text checks made with an API key are not stored and not used for training (section 4).
- No telemetry. No background processes. No shell commands. The plugin does not update itself.
- The key is read through Hermes (`agent.secret_scope`).

Errors from the API are returned to the agent as text: 401 (key rejected), 402 (not enough credits), 429 (rate limit).

## Development

No dependencies besides the standard library.

```
python3 -m unittest discover -s tests
```

Tests mock the HTTP layer and make no network calls.

## License

MIT
