"""Small startup probe; never log API keys, request URLs, or provider error text."""
import logging
import os
from datetime import datetime, timezone
import httpx

log=logging.getLogger('codeverio')
AI_STATUS={'state':'not_checked','checked_at':None}

async def check_ai_connection():
    key=os.getenv('OPENAI_API_KEY')
    state='not_configured'
    if key:
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response=await client.post('https://api.openai.com/v1/responses',headers={'Authorization':'Bearer '+key},json={
                    'model':os.getenv('OPENAI_MODEL','gpt-4.1-mini'),'input':'Reply with the single word OK.','max_output_tokens':64,'store':False})
            if response.status_code==200:
                output=response.json().get('output',[])
                state='ready' if any(part.get('text') for item in output for part in item.get('content',[]) if part.get('type')=='output_text') else 'empty_response'
            elif response.status_code==401:state='invalid_key'
            elif response.status_code==429:
                error=response.json().get('error',{});code=error.get('code')
                states={'insufficient_quota':'quota_exhausted','billing_hard_limit_reached':'quota_exhausted',
                        'credit_balance_exhausted':'credit_balance_exhausted',
                        'organization_usage_limit_exceeded':'organization_usage_limit_exceeded',
                        'organization_spend_limit_exceeded':'organization_spend_limit_exceeded',
                        'project_spend_limit_exceeded':'project_spend_limit_exceeded',
                        'rate_limit_exceeded':'request_rate_limit'}
                state=states.get(code,'quota_exhausted' if error.get('type')=='insufficient_quota' else 'quota_or_rate_limit')
            elif response.status_code in [400,403,404]:state='model_or_access_error'
            else:state='provider_unavailable'
        except Exception:state='connection_error'
    AI_STATUS.update(state=state,checked_at=datetime.now(timezone.utc).isoformat())
    log.warning('AI connection check: %s',state)
    return dict(AI_STATUS)
