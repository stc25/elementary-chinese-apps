"""Client for the Ollama chat API, used for feedback on writing and role-plays.

Works with Ollama Cloud (the course uses kimi-k3) and a local Ollama server: only the URL, model and
API key differ, and they come from the app config.
"""

import json

import requests
from flask import current_app


class LLMError(Exception):
    """The model could not be reached or didn't give a usable answer. The message is safe to show."""


class OllamaClient:
    def __init__(self, url, model, api_key="", timeout=120):
        self.url = url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    @classmethod
    def from_app(cls):
        c = current_app.config
        return cls(c["OLLAMA_URL"], c["OLLAMA_MODEL"], c["OLLAMA_API_KEY"], c["OLLAMA_TIMEOUT"])

    def chat(self, messages, schema=None, temperature=0.3):
        """Send a list of {"role", "content"} messages and return the reply text.
        With a JSON schema, Ollama constrains the reply to match it."""
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,  # reasoning models can "think" first; feedback doesn't need it and it's slower
            "options": {"temperature": temperature},
        }
        if schema:
            body["format"] = schema
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            r = requests.post(f"{self.url}/api/chat", json=body, headers=headers, timeout=self.timeout)
        except requests.RequestException as exc:
            raise LLMError("The feedback service can't be reached at the moment. Please try again later.") from exc
        if r.status_code != 200:
            raise LLMError(f"The feedback service returned an error ({r.status_code}). Please try again later.")
        return r.json().get("message", {}).get("content", "")

    def chat_json(self, messages, schema, retries=1):
        """Like chat(), but parse the reply as JSON. Retries once if the reply isn't valid JSON.

        A local Ollama server enforces `format`, but Ollama Cloud does not, so the schema is also stated
        in the system message, and a reply wrapped in a code fence or in prose is unwrapped."""
        messages = with_json_instruction(messages, schema)
        for attempt in range(retries + 1):
            text = self.chat(messages, schema=schema)
            try:
                return parse_json(text)
            except ValueError:
                if attempt == retries:
                    raise LLMError("The feedback service gave an answer that couldn't be read. Please try again.")


JSON_INSTRUCTION = ("\n\nAnswer with one JSON object only: no Markdown, no code fence and no text before or "
                    "after it. It must match this JSON schema:\n")


def with_json_instruction(messages, schema):
    """A copy of messages with the JSON instruction and schema added to the system message."""
    note = JSON_INSTRUCTION + json.dumps(schema, ensure_ascii=False)
    messages = [dict(m) for m in messages]
    if messages and messages[0]["role"] == "system":
        messages[0]["content"] += note
    else:
        messages.insert(0, {"role": "system", "content": note.strip()})
    return messages


def parse_json(text):
    """The JSON object in a reply, also when it is wrapped in a code fence or surrounded by text.
    Raises ValueError if there is none."""
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("no JSON object in the reply")
        try:
            value = json.loads(text[start:end + 1])
        except json.JSONDecodeError as exc:
            raise ValueError("invalid JSON in the reply") from exc
    if not isinstance(value, dict):
        raise ValueError("the reply is not a JSON object")
    return value
