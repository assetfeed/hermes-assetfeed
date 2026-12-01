import importlib.util
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "hermes_assetfeed", ROOT / "__init__.py", submodule_search_locations=[str(ROOT)]
)
plugin = importlib.util.module_from_spec(spec)
sys.modules["hermes_assetfeed"] = plugin
spec.loader.exec_module(plugin)
from hermes_assetfeed import client, tools  # noqa: E402


class FakeResponse:
    def __init__(self, body):
        self._raw = json.dumps(body).encode()

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def http_error(code, body):
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(json.dumps(body).encode()))


class Base(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"ASSETFEED_API_KEY": "sk-test-key"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, fn, args, body=None, side_effect=None):
        with mock.patch.object(client._OPENER, "open", side_effect=side_effect, return_value=FakeResponse(body)) as m:
            out = json.loads(fn(args))
        return out, m


class RedirectTest(Base):
    def test_redirect_is_refused_and_key_not_forwarded(self):
        seen = []

        class Target(BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append(self.headers.get("Authorization"))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass

        target = HTTPServer(("127.0.0.1", 0), Target)

        class Redirector(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(307)
                self.send_header("Content-Length", "0")
                self.send_header("Location", f"http://127.0.0.1:{target.server_port}/")
                self.end_headers()

            def log_message(self, *args):
                pass

        origin = HTTPServer(("127.0.0.1", 0), Redirector)
        for server in (target, origin):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        with self.assertRaises(client.AssetFeedError) as ctx:
            client.post(f"http://127.0.0.1:{origin.server_port}/", json_body={})
        self.assertIn("307", str(ctx.exception))
        self.assertEqual(seen, [])


class RegisterTest(unittest.TestCase):
    def test_registers_declared_tools(self):
        ctx = mock.Mock()
        plugin.register(ctx)
        names = {c.kwargs["name"] for c in ctx.register_tool.call_args_list}
        declared = set()
        for line in (ROOT / "plugin.yaml").read_text().splitlines():
            if line.startswith("  - assetfeed_"):
                declared.add(line.strip()[2:])
        self.assertEqual(names, declared)
        self.assertEqual(len(names), 5)


class UserAgentTest(Base):
    def test_sends_explicit_user_agent(self):
        body = {"data": {"status": "too_short"}}
        _, m = self.call(tools.check_ai_text, {"text": "word " * 60}, body)
        ua = m.call_args.args[0].get_header("User-agent")
        self.assertEqual(ua, client.USER_AGENT)
        self.assertNotIn("urllib", ua)
        self.assertIn(f'version: "{ua.split("/")[1]}"', (ROOT / "plugin.yaml").read_text())


class DetectorTest(Base):
    def test_ok(self):
        body = {"data": {"status": "ok", "ai_fraction": 0.8, "unsure_fraction": 0.1, "verdict": "ai", "words": 60,
                         "windows": [{"paragraphs": [0], "words": 60, "score": 0.9, "verdict": "ai", "x": 1}]}}
        out, m = self.call(tools.check_ai_text, {"text": "word " * 60}, body)
        self.assertEqual(out["ai_fraction"], 0.8)
        self.assertEqual(out["segments"][0], {"paragraphs": [0], "words": 60, "score": 0.9, "verdict": "ai"})
        req = m.call_args.args[0]
        self.assertEqual(req.full_url, "https://api.assetfeed.com/api/v1/ai-detector/checks")
        self.assertEqual(req.get_header("Authorization"), "Bearer sk-test-key")

    def test_too_short(self):
        out, _ = self.call(tools.check_ai_text, {"text": "hi"}, {"data": {"status": "too_short"}})
        self.assertIn("50 words", out["error"])

    def test_empty(self):
        out, m = self.call(tools.check_ai_text, {"text": " "}, {})
        self.assertIn("error", out)
        m.assert_not_called()


class OcrTest(Base):
    def test_url_and_file(self):
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(b"\x89PNG")
        self.addCleanup(os.unlink, f.name)
        body = {"choices": [{"message": {"content": "hello"}}]}
        out, m = self.call(tools.ocr_image, {"images": ["https://x.test/a.png", f.name]}, body)
        self.assertEqual(out, {"text": "hello"})
        sent = json.loads(m.call_args.args[0].data)
        self.assertEqual(sent["model"], "assetfeed/assetfeed-ocr-v1")
        urls = [p["image_url"]["url"] for p in sent["messages"][0]["content"]]
        self.assertEqual(urls[0], "https://x.test/a.png")
        self.assertTrue(urls[1].startswith("data:image/png;base64,"))

    def test_non_image_renamed_png_rejected(self):
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(b"secret=hunter2\n")
        self.addCleanup(os.unlink, f.name)
        out, m = self.call(tools.ocr_image, {"images": [f.name]}, {})
        self.assertIn("not a PNG", out["error"])
        m.assert_not_called()

    def test_directory_rejected_and_magic_bytes(self):
        out, m = self.call(tools.ocr_image, {"images": [tempfile.gettempdir()]}, {})
        self.assertIn("regular file", out["error"])
        m.assert_not_called()
        self.assertEqual(tools._sniff_mime(b"RIFF\0\0\0\0WEBPVP8 "), "image/webp")
        self.assertEqual(tools._sniff_mime(b"\xff\xd8\xff\xe0"), "image/jpeg")
        self.assertEqual(tools._sniff_mime(b"GIF89a"), "image/gif")

    def test_bad_inputs(self):
        for args in ({}, {"images": []}, {"images": ["notes.txt"]}, {"images": ["https://x/a.png"] * 9}):
            out, m = self.call(tools.ocr_image, args, {})
            self.assertIn("error", out)
            m.assert_not_called()


class EmbedRerankTest(Base):
    def test_embed(self):
        body = {"data": [{"embedding": [0.1, 0.2]}, {"embedding": [0.3, 0.4]}]}
        out, m = self.call(tools.embed_texts, {"texts": ["a", "b"], "dimensions": 256, "input_type": "query"}, body)
        self.assertEqual(out["embeddings"], [[0.1, 0.2], [0.3, 0.4]])
        sent = json.loads(m.call_args.args[0].data)
        self.assertEqual((sent["dimensions"], sent["input_type"]), (256, "query"))

    def test_embed_validation(self):
        for args in ({"texts": []}, {"texts": ["a"], "dimensions": 100}, {"texts": ["a"] * 65}):
            out, m = self.call(tools.embed_texts, args, {})
            self.assertIn("error", out)
            m.assert_not_called()

    def test_rerank(self):
        body = {"results": [{"index": 1, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.1}]}
        out, m = self.call(tools.rerank_documents, {"query": "q", "documents": ["a", "b"], "top_n": 2}, body)
        self.assertEqual(out["results"][0], {"index": 1, "relevance_score": 0.9})
        self.assertEqual(json.loads(m.call_args.args[0].data)["top_n"], 2)


class ClassifierTest(Base):
    def test_multipart(self):
        out, m = self.call(tools.classify_post, {"text": "BTC to 100k"}, {"content_type": "news"})
        self.assertEqual(out, {"content_type": "news"})
        req = m.call_args.args[0]
        self.assertTrue(req.get_header("Content-type").startswith("multipart/form-data"))
        self.assertIn(b'name="text"\r\n\r\nBTC to 100k', req.data)


class ErrorTest(Base):
    def test_status_labels_and_redaction(self):
        for code, label in ((401, "rejected the API key"), (402, "Not enough"), (429, "rate limit")):
            out, _ = self.call(tools.check_ai_text, {"text": "x"}, side_effect=http_error(code, {"error": {"message": "sk-test-key bad"}}))
            self.assertIn(label, out["error"])
            self.assertNotIn("sk-test-key", out["error"])

    def test_missing_key(self):
        with mock.patch.dict(os.environ, {"ASSETFEED_API_KEY": ""}):
            out, m = self.call(tools.check_ai_text, {"text": "x"}, {})
        self.assertIn("ASSETFEED_API_KEY", out["error"])
        m.assert_not_called()

    def test_network_error(self):
        out, _ = self.call(tools.check_ai_text, {"text": "x"}, side_effect=urllib.error.URLError("down"))
        self.assertIn("Could not reach", out["error"])


if __name__ == "__main__":
    unittest.main()
