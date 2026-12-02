"""Clients Gemini et mock pour la génération de tests."""

import re
from abc import ABC, abstractmethod

from app.retrieval import RetrievedContext


class LLMClient(ABC):
    @abstractmethod
    async def generate(self, prompt: str) -> str:
        """Envoie le prompt au LLM, renvoie sa réponse texte brute."""


class GeminiLLM(LLMClient):
    """Client pour l'API Gemini native (generateContent)."""

    def __init__(self, api_key: str, base_url: str, model: str):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model.removeprefix("models/")

    async def generate(self, prompt: str) -> str:
        import httpx

        if not self.api_key:
            raise RuntimeError(
                "LLM_PROVIDER=gemini mais aucune LLM_API_KEY n'est configurée. "
                "Ajoute une clé Gemini dans le fichier .env."
            )

        async with httpx.AsyncClient(timeout=180.0) as client:
            response = await client.post(
                f"{self.base_url}/models/{self.model}:generateContent",
                headers={"x-goog-api-key": self.api_key},
                json={
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0, "maxOutputTokens": 4096},
                },
            )
        response.raise_for_status()
        data = response.json()
        candidates = data.get("candidates", [])
        if not candidates:
            raise RuntimeError("Gemini n'a renvoyé aucune réponse candidate.")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "\n".join(part["text"] for part in parts if "text" in part)
        if not text:
            raise RuntimeError("Gemini n'a renvoyé aucun contenu texte.")
        return text


class MockLLM(LLMClient):
    """Génère des tests simples sans appel réseau."""

    async def generate(self, prompt: str) -> str:
        function_name = self._extract_function_name(prompt)
        branch_lines = re.findall(r"Ligne (\d+), type '(\w+)'(?:\s*\(condition\s*:\s*(.*?)\))?", prompt)

        test_lines = [
            "import pytest",
            f"from fonction import {function_name}",
            "",
        ]

        if not branch_lines:
            test_lines += [
                f"def test_{function_name}_basic():",
                f"    # Test simple généré en mode mock.",
                f"    result = {function_name}()",
                "    assert result is not None",
                "",
            ]
        else:
            for i, (line, branch_type, condition) in enumerate(branch_lines):
                test_lines += [
                    f"def test_{function_name}_branch_{i}_line_{line}():",
                    f"    # Branche {branch_type} détectée ligne {line}.",
                    f"    # Ajouter des arguments pour tester ce cas.",
                    f"    pass",
                    "",
                ]

        return "\n".join(test_lines)

    @staticmethod
    def _extract_function_name(prompt: str) -> str:
        match = re.search(r"La fonction cible à tester est\s*:\s*(\w+)", prompt)
        return match.group(1) if match else "target_function"


def extract_python_code(llm_response: str) -> str:
    """Extrait le dernier bloc de code de la réponse du LLM."""
    code_blocks = re.findall(r"```(?:python)?\n(.*?)```", llm_response, re.DOTALL)
    if code_blocks:
        return code_blocks[-1].strip()
    # La réponse entière peut déjà contenir le code.
    return llm_response.strip()
