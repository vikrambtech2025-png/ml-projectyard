from typing import Generator, Optional
from config import Config


class LLMProvider:
    def __init__(self, provider_name: Optional[str] = None, model: Optional[str] = None):
        self.provider_name = provider_name or Config.LLM_PROVIDER
        self._model = model or Config.MODEL
        self._client = None

    def reconfigure(self, provider_name: str, model: str):
        if provider_name != self.provider_name or model != self._model:
            self.provider_name = provider_name
            self._model = model
            self._client = None

    def _get_openai_client(self):
        try:
            from openai import OpenAI
            return OpenAI(api_key=Config.OPENAI_API_KEY)
        except Exception as e:
            raise RuntimeError(f"Failed to initialize OpenAI client: {e}")

    def _get_ollama_client(self):
        try:
            from openai import OpenAI
            return OpenAI(base_url=f"{Config.OLLAMA_BASE_URL}/v1", api_key="ollama")
        except Exception as e:
            raise RuntimeError(f"Failed to initialize Ollama client: {e}")

    def _get_gemini_client(self):
        try:
            import google.generativeai as genai
            genai.configure(api_key=Config.GEMINI_API_KEY)
            return genai
        except Exception as e:
            raise RuntimeError(f"Failed to initialize Gemini client: {e}")

    def get_client(self):
        if self._client is None:
            if self.provider_name == "openai":
                self._client = self._get_openai_client()
            elif self.provider_name == "ollama":
                self._client = self._get_ollama_client()
            elif self.provider_name == "gemini":
                self._client = self._get_gemini_client()
            else:
                raise ValueError(f"Unknown LLM provider: {self.provider_name}")
        return self._client

    def test_connection(self) -> tuple[bool, str]:
        try:
            if self.provider_name == "ollama":
                import urllib.request
                resp = urllib.request.urlopen(f"{Config.OLLAMA_BASE_URL}/api/tags", timeout=5)
                if resp.getcode() == 200:
                    return True, "Ollama connected"
                return False, f"Ollama returned status {resp.getcode()}"
            elif self.provider_name == "openai":
                if not Config.OPENAI_API_KEY:
                    return False, "No OpenAI API key set"
                self.get_client()
                return True, "OpenAI configured"
            elif self.provider_name == "gemini":
                if not Config.GEMINI_API_KEY:
                    return False, "No Gemini API key set"
                return True, "Gemini configured"
            return False, f"Unknown provider: {self.provider_name}"
        except Exception as e:
            return False, str(e)

    def list_ollama_models(self) -> list[str]:
        try:
            import urllib.request
            import json
            resp = urllib.request.urlopen(f"{Config.OLLAMA_BASE_URL}/api/tags", timeout=5)
            data = json.loads(resp.read().decode())
            return [m["name"] for m in data.get("models", [])]
        except Exception:
            return []

    def generate(self, prompt: str) -> str:
        client = self.get_client()
        if self.provider_name == "openai":
            response = client.responses.create(
                model=self._model,
                input=prompt,
            )
            return response.output_text
        elif self.provider_name == "ollama":
            response = client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
            )
            return response.choices[0].message.content
        elif self.provider_name == "gemini":
            model = client.GenerativeModel(self._model)
            response = model.generate_content(prompt)
            return response.text
        return ""

    def generate_stream(self, prompt: str) -> Generator[str, None, None]:
        client = self.get_client()
        if self.provider_name == "openai":
            stream = client.responses.create(
                model=self._model,
                input=prompt,
                stream=True,
            )
            for event in stream:
                if event.type == "response.output_text.delta":
                    yield event.delta
        elif self.provider_name == "ollama":
            stream = client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": prompt}],
                stream=True,
            )
            for chunk in stream:
                if chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        elif self.provider_name == "gemini":
            model = client.GenerativeModel(self._model)
            response = model.generate_content(prompt, stream=True)
            for chunk in response:
                if chunk.text:
                    yield chunk.text
