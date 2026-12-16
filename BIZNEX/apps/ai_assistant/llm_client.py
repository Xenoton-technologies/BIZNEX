import json
import os
from django.conf import settings
from urllib import request
from urllib.error import HTTPError, URLError


class AIConfigurationError(Exception):
    pass


class AIProviderError(Exception):
    pass


class LLMClient:
    def chat(self, messages):
        if getattr(settings, 'AI_DEMO_MODE', False):
            user_text = messages[-1].get('content', '').strip() if messages else ''
            answer = (
                'Demo mode: I can outline the BMC (Business Master Communion) workflow, but this response is not from a live AI provider. '
                'Ask me about members, referrals, meetings or database-backed business networking actions.'
            )
            if user_text:
                answer += f'\n\nYou asked: "{user_text[:500]}"'
            return answer, {'prompt_tokens': 0, 'completion_tokens': 0, 'demo': True}
        if not getattr(settings, 'AI_ENABLED', False):
            raise AIConfigurationError('AI assistant is disabled. Configure AI_ENABLED in your environment.')
        api_key = getattr(settings, 'AI_API_KEY', '').strip()
        model = getattr(settings, 'AI_MODEL', '').strip()
        if not api_key or not model:
            raise AIConfigurationError(
                'AI assistant is not configured yet. Add AI_API_KEY and AI_MODEL to your server environment.'
            )
        base_url = getattr(settings, 'AI_BASE_URL', 'https://api.openai.com/v1').rstrip('/')
        payload = json.dumps({
            'model': model,
            'messages': messages,
            'temperature': 0.2,
        }).encode('utf-8')
        req = request.Request(
            f'{base_url}/chat/completions',
            data=payload,
            headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
            method='POST',
        )
        try:
            with request.urlopen(req, timeout=30) as response:
                data = json.loads(response.read().decode('utf-8'))
        except (HTTPError, URLError, TimeoutError) as exc:
            raise AIProviderError(f'The AI provider could not complete the request: {exc}') from exc
        try:
            choice = data['choices'][0]['message']['content']
            usage = data.get('usage', {})
            return choice, usage
        except (KeyError, IndexError, TypeError) as exc:
            raise AIProviderError('The AI provider returned an unexpected response.') from exc