import json
import unittest
from unittest.mock import patch

from gemini_preview import GeminiPreview, MAX_CALLS


class FakeResponse:
    def __init__(self, text):
        self.text = text

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps({"candidates": [{"content": {"parts": [{"text": self.text}]}}]}).encode()


class GeminiPreviewTests(unittest.TestCase):
    def test_unsupported_question_uses_faq_without_provider(self):
        preview = GeminiPreview(key="test-key", enabled=True)
        with patch("gemini_preview.urlopen") as transport:
            self.assertIsNone(preview.try_answer([{"role": "user", "content": "My email is x@y.com"}]))
            self.assertIsNone(preview.try_answer([{"role": "user", "content": "¿Cuánto cuesta la maestría?"}]))
            self.assertIsNone(preview.try_answer([{"role": "user", "content": "¿Cuándo abre la inscripción?"}]))
            transport.assert_not_called()

    def test_request_uses_key_header_and_grounding_without_tools(self):
        question = "Cuéntame cuáles son las opciones de doctorado"
        model_text = (
            "La UNMSM ofrece el Doctorado en Deep Tech y el Doctorado en Ingeniería "
            "de Sistemas e Informática."
        )
        preview = GeminiPreview(key="test-key", enabled=True)
        with patch("gemini_preview.urlopen", return_value=FakeResponse(model_text)) as transport:
            result = preview.try_answer([{"role": "user", "content": question}])
        request = transport.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(request.headers["X-goog-api-key"], "test-key")
        self.assertNotIn("test-key", request.full_url)
        self.assertIn("Doctorado en Deep Tech", payload["systemInstruction"]["parts"][0]["text"])
        self.assertEqual(payload["contents"][0]["parts"][0]["text"], question)
        self.assertNotIn("tools", payload)
        self.assertEqual(result["fuente"], "llm")
        self.assertIn("formulario Quiero información", result["respuesta"])

    def test_history_roles_and_personal_data_are_redacted(self):
        preview = GeminiPreview(key="test-key", enabled=True)
        messages = [
            {"role": "user", "content": "Quiero estudiar maestría. Mi correo es ana@example.com"},
            {"role": "assistant", "content": "Escribe al 987654321."},
            {"role": "user", "content": "¿Y los requisitos? Mi DNI es 12345678"},
        ]
        with patch("gemini_preview.urlopen", return_value=FakeResponse("Los requisitos de maestría incluyen la constancia SUNEDU.")) as transport:
            result = preview.try_answer(messages)
        payload = json.loads(transport.call_args.args[0].data)
        self.assertEqual([item["role"] for item in payload["contents"]], ["user", "model", "user"])
        serialized = json.dumps(payload)
        for secret in ("ana@example.com", "987654321", "12345678"):
            self.assertNotIn(secret, serialized)
        self.assertIn("[CORREO]", serialized)
        self.assertIn("[TELEFONO]", serialized)
        self.assertIn("[DNI]", serialized)
        self.assertEqual(result["fuente"], "llm")

    def test_unsupported_model_output_falls_back(self):
        preview = GeminiPreview(key="test-key", enabled=True)
        with patch("gemini_preview.urlopen", return_value=FakeResponse("La inscripción cuesta S/ 1200 en 2027.")):
            self.assertIsNone(preview.try_answer([{"role": "user", "content": "¿Qué maestrías ofrecen?"}]))
        with patch("gemini_preview.urlopen", return_value=FakeResponse("La UNMSM ofrece dos doctorados semipresenciales.")):
            self.assertIsNone(preview.try_answer([{"role": "user", "content": "¿Qué doctorados ofrecen?"}]))

    def test_admission_steps_use_gemini_with_snapshot(self):
        preview = GeminiPreview(key="test-key", enabled=True)
        question = "Explícame el proceso de admisión al posgrado"
        with patch("gemini_preview.urlopen", return_value=FakeResponse("El proceso de admisión incluye revisar vacantes, requisitos y resultados.")) as transport:
            result = preview.try_answer([{"role": "user", "content": question}])
        instruction = json.loads(transport.call_args.args[0].data)["systemInstruction"]["parts"][0]["text"]
        self.assertIn("consultar cronograma", instruction)
        self.assertEqual(result["fuente"], "llm")
        self.assertIn("formulario Quiero información", result["respuesta"])

    def test_call_limit(self):
        preview = GeminiPreview(key="test-key", enabled=True)
        model_text = "La UNMSM ofrece el Doctorado en Deep Tech y el Doctorado en Ingeniería de Sistemas."
        with patch("gemini_preview.urlopen", return_value=FakeResponse(model_text)) as transport:
            for _ in range(MAX_CALLS + 1):
                preview.try_answer([{"role": "user", "content": "¿Qué doctorados ofrecen?"}])
        self.assertEqual(transport.call_count, MAX_CALLS)


if __name__ == "__main__":
    unittest.main()
