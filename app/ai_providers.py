"""Server-selected AI providers. Keys never leave this module's HTTP requests."""
import os
import httpx


def bounded_env(name, default, low, high):
    try:
        return max(low, min(high, int(os.getenv(name, default))))
    except (ValueError, TypeError):
        return default


def route_for(plan):
    if plan == 'free':
        return 'deepseek'
    return 'openai_mentor' if plan in ('mentor', 'center') else 'openai'


def settings(route):
    if route == 'deepseek':
        return {'provider': 'deepseek', 'model': os.getenv('DEEPSEEK_MODEL', 'deepseek-flash'),
                'key': os.getenv('DEEPSEEK_API_KEY', '').strip(),
                'url': 'https://api.deepseek.com/chat/completions',
                'max_tokens': bounded_env('DEEPSEEK_MAX_OUTPUT_TOKENS', 2048, 256, 8192)}
    model = os.getenv('OPENAI_MODEL', 'gpt-6.2-sol')
    if route == 'openai_mentor':
        model = os.getenv('OPENAI_MENTOR_MODEL', 'gpt-6.2-astra')
    return {'provider': 'openai', 'model': model, 'key': os.getenv('OPENAI_API_KEY', '').strip(),
            'url': 'https://api.openai.com/v1/responses',
            'max_tokens': bounded_env('OPENAI_MAX_OUTPUT_TOKENS', 4096, 1024, 16384)}


def public_settings(route):
    s = settings(route)
    return {'provider': s['provider'], 'model': s['model'], 'configured': bool(s['key'])}


def payload(s, instructions, messages, probe=False):
    if s['provider'] == 'deepseek':
        return {'model': s['model'], 'messages': [{'role': 'system', 'content': instructions}] + messages,
                'thinking': {'type': 'disabled'}, 'max_tokens': 64 if probe else s['max_tokens'], 'stream': False}
    body = {'model': s['model'], 'instructions': instructions, 'input': messages,
            'max_output_tokens': 1024 if probe else s['max_tokens'], 'store': False}
    if s['model'].startswith(('gpt-5', 'gpt-6', 'o3', 'o4')):
        effort = os.getenv('OPENAI_REASONING_EFFORT', 'low')
        body['reasoning'] = {'effort': effort if effort in ('low', 'medium', 'high') else 'low'}
    return body


def response_text(data, provider):
    if provider == 'deepseek':
        choices = data.get('choices', [])
        return str(choices[0].get('message', {}).get('content') or '').strip() if choices else ''
    return '\n'.join(part.get('text', '') for item in data.get('output', [])
                     for part in item.get('content', []) if part.get('type') == 'output_text').strip()


async def complete(route, instructions, messages):
    s = settings(route)
    async with httpx.AsyncClient(timeout=httpx.Timeout(90, connect=10)) as client:
        response = await client.post(s['url'], headers={'Authorization': 'Bearer ' + s['key']},
                                     json=payload(s, instructions, messages))
        response.raise_for_status()
        answer = response_text(response.json(), s['provider'])
    if not answer:
        raise ValueError('empty_response')
    return answer
