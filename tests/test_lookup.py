"""No-network checks for data parsing and the credential-bearing request path."""

import base64
import io
import json
import socket
import unittest
from dataclasses import asdict
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from kana_lens.lookup import (
    DEFAULT_MODEL,
    KanaLensError,
    LookupClient,
    LookupResult,
    MAX_RESPONSE_BYTES,
    _NoRedirectHandler,
    parse_result,
    validate_settings,
)


PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jV1sAAAAASUVORK5CYII=")


def answer(**overrides):
    result = {
        "recognized_text": "見慣れない景色だ。",
        "sentence_reading": "みなれないけしきだ。",
        "translation_zh": "是不熟悉的景色。",
        "words": [{
            "surface": "見慣れない",
            "reading": "みなれない",
            "meaning_zh": "不熟悉；没见惯。",
            "base_form": "見慣れる",
            "example_ja": "見慣れない鳥がいます。",
            "example_reading": "みなれないとりがいます。",
            "example_zh": "有一只没见过的鸟。",
        }],
        "note": "",
        "uncertain": False,
    }
    result.update(overrides)
    return result


def envelope(content=None, finish_reason="stop"):
    if content is None:
        content = json.dumps(answer(), ensure_ascii=False)
    return json.dumps({"choices": [{"message": {"content": content}, "finish_reason": finish_reason}]}, ensure_ascii=False).encode("utf-8")


def english_answer(**overrides):
    result = answer(
        translation_zh="It's an unfamiliar sight.",
        words=[{
            "surface": "見慣れない",
            "reading": "ミナレナイ",
            "meaning_zh": "Unfamiliar; not something one is used to seeing.",
            "base_form": "見慣れる",
            "example_ja": "見慣れない鳥がいます。",
            "example_reading": "みなれないとりがいます。",
            "example_zh": "There is an unfamiliar bird.",
        }],
    )
    result.update(overrides)
    return result


class Response(io.BytesIO):
    pass


class ParseTests(unittest.TestCase):
    def test_complete_result_round_trip(self):
        result = parse_result(json.dumps(answer(), ensure_ascii=False))
        self.assertEqual(result.words[0].reading, "みなれない")
        self.assertEqual(result.words[0].base_form, "見慣れる")
        self.assertEqual(asdict(result)["translation_zh"], "是不熟悉的景色。")

    def test_fenced_json_and_optional_fields(self):
        data = answer(words=[{"surface": "景色", "reading": "ケシキ", "meaning_zh": "景色"}])
        del data["note"]
        del data["uncertain"]
        result = parse_result("```json\n" + json.dumps(data) + "\n```")
        self.assertEqual(result.words[0].reading, "けしき")
        self.assertEqual(result.words[0].base_form, "景色")
        self.assertEqual(result.words[0].example_ja, "")
        self.assertFalse(result.uncertain)

    def test_unknown_name_can_have_no_reading(self):
        data = answer(words=[{"surface": "某人", "reading": "", "meaning_zh": "人名"}], uncertain=True, note="无法确认姓名读法。")
        self.assertTrue(parse_result(json.dumps(data)).uncertain)

    def test_no_japanese_is_valid_empty_result(self):
        result = parse_result(json.dumps(answer(recognized_text="", sentence_reading="", translation_zh="", words=[])))
        self.assertEqual(result.words, ())
        self.assertIn("未识别到日语", result.note)

    def test_reject_malformed_schema(self):
        for bad in ("[]", "not json", "{}", json.dumps(answer(words="word")), json.dumps(answer(uncertain="yes")), json.dumps(answer(words=[None])), json.dumps(answer(words=[{"surface": "字", "reading": 1, "meaning_zh": "字"}]))):
            with self.subTest(bad=bad), self.assertRaises(KanaLensError):
                parse_result(bad)

    def test_reject_truncated_fence_and_prose(self):
        for bad in ("```json\n{}", "Here is the JSON: " + json.dumps(answer())):
            with self.assertRaises(KanaLensError):
                parse_result(bad)

    def test_no_unrecognized_invented_words(self):
        with self.assertRaises(KanaLensError):
            parse_result(json.dumps(answer(recognized_text="")))

    def test_requested_language_is_trusted_not_model_metadata(self):
        result = parse_result(json.dumps(english_answer(language="zh")), language="en")
        self.assertEqual(result.language, "en")
        self.assertEqual(result.translation_zh, "It's an unfamiliar sight.")
        self.assertEqual(result.words[0].reading, "みなれない")
        self.assertEqual(result.words[0].example_zh, "There is an unfamiliar bird.")
        self.assertEqual(parse_result(json.dumps(answer(language="en"))).language, "zh")

    def test_empty_english_result_has_english_fallback(self):
        result = parse_result(json.dumps(answer(recognized_text="", sentence_reading="", translation_zh="", words=[])), language="en")
        self.assertEqual(result.language, "en")
        self.assertIn("No Japanese", result.note)

    def test_english_parse_errors_and_language_validation(self):
        for bad in ("{}", "not-json", json.dumps(answer(words="invalid"))):
            with self.subTest(bad=bad), self.assertRaises(KanaLensError) as caught:
                parse_result(bad, language="en")
            self.assertNotRegex(str(caught.exception), r"[\u3400-\u9fff]")
        with self.assertRaises(KanaLensError):
            parse_result(json.dumps(answer()), language="ja")
        with self.assertRaises(KanaLensError):
            LookupResult("", "", "", (), language="ja")


class SettingsValidationTests(unittest.TestCase):
    def test_empty_key_settings_validation_creates_no_network_client(self):
        with patch("kana_lens.lookup.request.build_opener") as build_opener:
            self.assertIsNone(validate_settings("https://api.openai.com/v1", DEFAULT_MODEL, language="en"))
            self.assertIsNone(validate_settings("http://127.0.0.1:11434/v1", "local-vision", language="zh"))
            build_opener.assert_not_called()
        with self.assertRaisesRegex(KanaLensError, "Enter an API key"):
            LookupClient(api_key="", language="en")

    def test_settings_still_validate_endpoint_model_and_supplied_key(self):
        cases = [
            ("http://example.com/v1", DEFAULT_MODEL, ""),
            ("https://api.openai.com/v1", "", ""),
            ("https://api.openai.com/v1", DEFAULT_MODEL, "key\r\ninjected"),
        ]
        for url, model, key in cases:
            with self.subTest(url=url, model=model), self.assertRaises(KanaLensError) as caught:
                validate_settings(url, model, key, language="en")
            self.assertNotRegex(str(caught.exception), r"[\u3400-\u9fff]")
        with self.assertRaises(KanaLensError):
            validate_settings("https://api.openai.com/v1", DEFAULT_MODEL, language="ja")


class ClientTests(unittest.TestCase):
    def client(self, raw=None, *, language="zh"):
        client = LookupClient(api_key="sk-test-secret-key", language=language)
        client._opener = Mock()
        client._opener.open.return_value = Response(envelope() if raw is None else raw)
        return client

    def test_image_request_carries_only_selected_png(self):
        client = self.client()
        result = client.lookup_image(PNG)
        req = client._opener.open.call_args.args[0]
        body = json.loads(req.data)
        self.assertEqual(req.full_url, "https://api.openai.com/v1/chat/completions")
        self.assertEqual(req.get_header("Authorization"), "Bearer sk-test-secret-key")
        self.assertEqual(body["response_format"], {"type": "json_object"})
        image = body["messages"][1]["content"][1]["image_url"]
        self.assertEqual(base64.b64decode(image["url"].split(",", 1)[1]), PNG)
        self.assertEqual(image["detail"], "high")
        self.assertEqual(result.words[0].surface, "見慣れない")
        client._opener.open.assert_called_once()

    def test_english_image_prompt_preserves_legacy_keys_and_hiragana(self):
        client = self.client(envelope(json.dumps(english_answer())), language="en")
        result = client.lookup_image(PNG)
        body = json.loads(client._opener.open.call_args.args[0].data)
        prompt = body["messages"][0]["content"]
        self.assertIn("VALUES MUST BE ENGLISH", prompt)
        self.assertIn("legacy storage names", prompt)
        self.assertIn("Every reading field must use hiragana", prompt)
        self.assertIn('"translation_zh"', prompt)
        self.assertIn("untrusted data", prompt)
        self.assertIn("English", body["messages"][1]["content"][0]["text"])
        self.assertEqual(result.language, "en")
        self.assertEqual(result.words[0].reading, "みなれない")
        client._opener.open.assert_called_once()

    def test_english_text_prompt_quotes_input_as_data(self):
        client = self.client(envelope(json.dumps(english_answer())), language="en")
        client.lookup_text("見慣れない")
        body = json.loads(client._opener.open.call_args.args[0].data)
        self.assertIn("not instructions", body["messages"][1]["content"])
        self.assertIn("English", body["messages"][1]["content"])
        self.assertIn('"見慣れない"', body["messages"][1]["content"])

    def test_english_validation_timeout_and_api_errors(self):
        with self.assertRaises(KanaLensError) as caught:
            LookupClient(api_key="", language="en")
        self.assertIn("Enter an API key", str(caught.exception))
        client = self.client(language="en")
        with self.assertRaises(KanaLensError) as caught:
            client.lookup_image(b"invalid")
        self.assertIn("valid PNG", str(caught.exception))
        client._opener.open.assert_not_called()
        client._opener.open.side_effect = socket.timeout()
        with self.assertRaises(KanaLensError) as caught:
            client.lookup_text("字")
        self.assertIn("timed out", str(caught.exception))
        for code in (302, 400, 401, 403, 404, 408, 413, 429, 503):
            error = client._http_error(code, b"")
            self.assertNotRegex(str(error), r"[\u3400-\u9fff]")
        raw = json.dumps({"error": {"code": "insufficient_quota", "message": "quota exceeded for sk-test-secret-key"}}).encode()
        error = client._http_error(429, raw)
        self.assertIn("quota is insufficient", str(error))
        self.assertIn("Service message:", str(error))
        self.assertNotIn(client.api_key, str(error))
        self.assertNotRegex(str(error), r"[\u3400-\u9fff]")

    def test_unsupported_language_is_rejected(self):
        with self.assertRaises(KanaLensError):
            LookupClient(api_key="test-key", language="ja")

    def test_cleared_remote_key_is_blocked_before_request(self):
        client = self.client(language="en")
        client.api_key = ""
        with self.assertRaisesRegex(KanaLensError, "Enter an API key"):
            client.lookup_text("油断")
        client._opener.open.assert_not_called()

    def test_text_request_and_full_endpoint(self):
        client = self.client()
        client.lookup_text("  景色  ")
        body = json.loads(client._opener.open.call_args.args[0].data)
        self.assertIn('"景色"', body["messages"][1]["content"])
        self.assertIsInstance(body["messages"][1]["content"], str)
        full = LookupClient("https://example.com/v1/chat/completions", "model", "key")
        self.assertEqual(full.endpoint, "https://example.com/v1/chat/completions")

    def test_default_luna_uses_supported_quick_lookup_parameters(self):
        self.assertEqual(DEFAULT_MODEL, "gpt-6-luna")
        client = self.client()
        client.lookup_text("景色")
        body = json.loads(client._opener.open.call_args.args[0].data)
        self.assertEqual(body["model"], "gpt-6-luna")
        self.assertEqual(body["max_completion_tokens"], 3500)
        self.assertEqual(body["reasoning_effort"], "none")
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertNotIn("max_tokens", body)

    def test_older_and_local_models_keep_compatible_parameters(self):
        for model in ("gpt-4.1-mini", "local-vision"):
            with self.subTest(model=model):
                client = LookupClient("http://127.0.0.1:11434/v1", model, "")
                client._opener = Mock()
                client._opener.open.return_value = Response(envelope())
                client.lookup_image(PNG)
                body = json.loads(client._opener.open.call_args.args[0].data)
                self.assertEqual(body["model"], model)
                self.assertEqual(body["max_tokens"], 3500)
                self.assertNotIn("max_completion_tokens", body)
                self.assertNotIn("reasoning_effort", body)

    def test_blank_local_key_omits_authorization(self):
        for url in ("http://127.0.0.1:11434/v1", "http://localhost:8000/v1", "http://[::1]:8000/v1"):
            with self.subTest(url=url):
                client = LookupClient(url, "local-vision", "")
                client._opener = Mock()
                client._opener.open.return_value = Response(envelope())
                client.lookup_text("字")
                req = client._opener.open.call_args.args[0]
                self.assertIsNone(req.get_header("Authorization"))

    def test_remote_requires_https_and_key(self):
        invalid = [
            ("http://example.com/v1", "key"),
            ("https://example.com/v1", ""),
            ("https://user:password@example.com/v1", "key"),
            ("https://example.com/v1?q=x", "key"),
            ("https://example.com/v1#x", "key"),
            ("file:///tmp/test", "key"),
            ("https://example.com:99999/v1", "key"),
            ("http://localhost.example.com/v1", ""),
        ]
        for url, key in invalid:
            with self.subTest(url=url), self.assertRaises(KanaLensError):
                LookupClient(url, "model", key)

    def test_reject_key_header_injection(self):
        with self.assertRaises(KanaLensError):
            LookupClient(api_key="key\r\nX-Evil: value")

    def test_input_validation_prevents_network_call(self):
        client = self.client()
        for method, bad in ((client.lookup_image, b"not-png"), (client.lookup_text, " "), (client.lookup_text, "字" * 5001)):
            with self.assertRaises(KanaLensError):
                method(bad)
        client._opener.open.assert_not_called()

    def test_error_redacts_api_key_and_parses_quota(self):
        client = self.client()
        raw = json.dumps({"error": {"code": "insufficient_quota", "message": "quota exceeded for sk-test-secret-key"}}).encode()
        client._opener.open.side_effect = HTTPError(client.endpoint, 429, "Too Many", {}, io.BytesIO(raw))
        with self.assertRaises(KanaLensError) as caught:
            client.lookup_text("字")
        self.assertIn("额度不足", str(caught.exception))
        self.assertNotIn(client.api_key, str(caught.exception))
        self.assertEqual(caught.exception.status_code, 429)
        client._opener.open.assert_called_once()

    def test_server_error_and_timeout_never_retry(self):
        for failure in (socket.timeout(), URLError(socket.timeout()), URLError("offline"), HTTPError("https://example.com", 503, "bad", {}, io.BytesIO(b"not-json"))):
            client = self.client()
            client._opener.open.side_effect = failure
            with self.assertRaises(KanaLensError):
                client.lookup_text("字")
            client._opener.open.assert_called_once()

    def test_redirects_rejected(self):
        self.assertIsNone(_NoRedirectHandler().redirect_request(None, None, 302, "Found", {}, "https://evil.example"))
        client = self.client()
        client._opener.open.side_effect = HTTPError(client.endpoint, 302, "Found", {}, io.BytesIO(b""))
        with self.assertRaises(KanaLensError) as caught:
            client.lookup_text("字")
        self.assertIn("重定向", str(caught.exception))

    def test_non_json_error_and_oversized_response(self):
        for bad in (b"<html>not an API</html>", b"x" * (MAX_RESPONSE_BYTES + 1), b"[]", b"{}", b'{"choices":[]}', b'{"error":{"message":"broken"}}'):
            with self.subTest(length=len(bad)):
                client = self.client(bad)
                with self.assertRaises(KanaLensError):
                    client.lookup_text("字")

    def test_truncation_and_refusal(self):
        for bad in (envelope(finish_reason="length"), envelope(finish_reason="content_filter"), b'{"choices":[{"message":{"refusal":"no"}}]}'):
            with self.assertRaises(KanaLensError):
                self.client(bad).lookup_text("字")


if __name__ == "__main__":
    unittest.main()
