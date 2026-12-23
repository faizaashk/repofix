"""Mistral REST adapter with bounded retries and exact-request caching."""
import hashlib
import json
import os
import time
import httpx
from . import store

class ProviderError(RuntimeError):
    pass

class Mistral:
    def __init__(self):
        self.endpoint = 'https://api.mistral.ai/v1/chat/completions'
        self.label = 'Mistral'
        self.key = os.getenv('MISTRAL_API_KEY', '')
        self.model = os.getenv('MISTRAL_MODEL', 'mistral-small-latest')
        if not self.key:
            raise ValueError('Set MISTRAL_API_KEY in .env, or choose Offline demo')
        self.tokens = 0
        self.cache_hits = 0
        self.calls = 0

    def complete(self, messages):
        payload = {'model': self.model, 'messages': messages, 'temperature': 0.1,
                   'max_tokens': min(int(os.getenv('REPOFIX_MAX_TOKENS', '1800')), 4000),
                   'response_format': {'type': 'json_object'}}
        if self.label == 'OpenRouter':
            payload.pop('response_format', None)
            payload['reasoning'] = {'exclude': True}
        key = hashlib.sha256((self.endpoint + json.dumps(payload, sort_keys=True)).encode()).hexdigest()
        cached = store.cache_get(key)
        if cached:
            self.cache_hits += 1
            return cached
        for attempt in range(3):
            self.calls += 1
            try:
                response = httpx.post(self.endpoint,
                    headers={'Authorization': f'Bearer {self.key}'}, json=payload, timeout=120)
            except httpx.TransportError:
                if attempt == 2:
                    raise ProviderError(f'{self.label} connection failed after three attempts') from None
                time.sleep(2**attempt)
                continue
            if response.status_code == 429 or response.status_code >= 500:
                if attempt == 2:
                    raise ProviderError(f'{self.label} rate limit or service error after three attempts. Wait and check your quota.')
                try:
                    delay = float(response.headers.get('retry-after', 2**attempt))
                except ValueError:
                    delay = 2**attempt
                time.sleep(min(max(delay, 1), 20))
                continue
            if response.status_code != 200:
                try:
                    error = response.json()
                    detail = error.get('error', error)
                    message = detail.get('message', 'Request rejected') if isinstance(detail, dict) else 'Request rejected'
                except ValueError:
                    message = 'Request rejected'
                message = str(message).replace(self.key, '[redacted]')[:400]
                raise ProviderError(f'{self.label} HTTP {response.status_code}: {message}')
            data = response.json()
            self.tokens += data.get('usage', {}).get('total_tokens', 0)
            if data.get('error'):
                raise ProviderError(f'{self.label} returned a generation error; retry later.')
            choice = data['choices'][0]
            if choice.get('finish_reason') == 'length':
                raise ValueError(
                    'Model response was truncated. Return a shorter JSON result or a cited plan.'
                )
            content = choice['message'].get('content')
            if not isinstance(content, str):
                raise ValueError('Model returned no text; retry or increase output budget')
            content = content.strip()
            if content.startswith('```') and content.endswith('```'):
                content = content.split('\n', 1)[-1].rsplit('```', 1)[0].strip()
            try:
                result = json.loads(content)
            except ValueError:
                raise ValueError('Model output was not a JSON object. Return only the required JSON action.') from None
            if not isinstance(result, dict):
                raise ValueError('Model must return one JSON object')
            store.cache_set(key, result)
            return result


class OpenRouter(Mistral):
    def __init__(self):
        self.endpoint = 'https://openrouter.ai/api/v1/chat/completions'
        self.label = 'OpenRouter'
        self.key = os.getenv('OPENROUTER_API_KEY', '').strip()
        self.model = os.getenv('OPENROUTER_MODEL', 'nvidia/nemotron-3-ultra-550b-a55b:free').strip()
        if not self.key:
            raise ProviderError('Set OPENROUTER_API_KEY in .env, restart the app, and choose OpenRouter')
        if not self.model.endswith(':free'):
            raise ProviderError('This demo requires an OpenRouter model ID ending in :free to avoid paid model selection')
        self.tokens = self.cache_hits = self.calls = 0
