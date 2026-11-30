"""Small probes with allow-listed errors; no credentials or provider text in logs."""
import asyncio
import logging
from datetime import datetime, timezone
import httpx
from . import ai_providers

log = logging.getLogger('codeverio')
AI_STATUS = {'state': 'not_checked', 'checked_at': None}
PROVIDER_STATUS = {r: dict(AI_STATUS) for r in ('deepseek', 'openai', 'openai_mentor')}


def error_state(response):
    if response.status_code == 401:
        return 'invalid_key'
    if response.status_code == 402:
        return 'credit_balance_exhausted'
    if response.status_code == 429:
        error = response.json().get('error', {})
        states = {'insufficient_quota': 'quota_exhausted', 'billing_hard_limit_reached': 'quota_exhausted',
                  'credit_balance_exhausted': 'credit_balance_exhausted',
                  'organization_usage_limit_exceeded': 'organization_usage_limit_exceeded',
                  'organization_spend_limit_exceeded': 'organization_spend_limit_exceeded',
                  'project_spend_limit_exceeded': 'project_spend_limit_exceeded',
                  'rate_limit_exceeded': 'request_rate_limit'}
        return states.get(error.get('code'), 'quota_exhausted' if error.get('type') == 'insufficient_quota' else 'quota_or_rate_limit')
    return 'model_or_access_error' if response.status_code in (400, 403, 404) else 'provider_unavailable'


async def check_ai_connection(route='openai'):
    s = ai_providers.settings(route)
    state = 'not_configured'
    if s['key']:
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                response = await client.post(s['url'], headers={'Authorization': 'Bearer ' + s['key']},
                                            json=ai_providers.payload(s, 'Connection test.', [{'role': 'user', 'content': 'Reply with the single word OK.'}], probe=True))
            state = ('ready' if ai_providers.response_text(response.json(), s['provider']) else 'empty_response') if response.status_code == 200 else error_state(response)
        except Exception:
            state = 'connection_error'
    result = {'state': state, 'checked_at': datetime.now(timezone.utc).isoformat(), **ai_providers.public_settings(route)}
    PROVIDER_STATUS[route] = result
    if route == 'openai':
        AI_STATUS.update(result)
    log.warning('AI connection check (%s): %s', route, state)
    return dict(result)


async def check_all_connections():
    await asyncio.gather(*(check_ai_connection(r) for r in PROVIDER_STATUS))
    return {r: dict(s) for r, s in PROVIDER_STATUS.items()}
