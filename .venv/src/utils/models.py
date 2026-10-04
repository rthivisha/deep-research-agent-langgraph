import os

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()


class LazyLLM:
    def __init__(self):
        self._llm = None

    def _build_llm(self):
        api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "Missing API key. Set GOOGLE_API_KEY or GEMINI_API_KEY in your environment or .env file."
            )
        return ChatGoogleGenerativeAI(
            model="gemini-3.5-flash-lite",
            temperature=0,
            api_key=api_key,
        )

    def _get_llm(self):
        if self._llm is None:
            self._llm = self._build_llm()
        return self._llm

    def __getattr__(self, name):
        return getattr(self._get_llm(), name)


llm = LazyLLM()
