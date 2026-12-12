import json, os, time, math
from pathlib import Path
from typing import TypedDict, Annotated
from operator import add
from langgraph.graph import StateGraph, START, END
from fastapi import FastAPI, HTTPException, Request as WebRequest
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import httpx

ROOT = Path(__file__).parent
EVENTS = json.loads((ROOT/'events.json').read_text(encoding='utf-8-sig'))

DAILY_MODEL_LIMIT = int(os.getenv('DAILY_MODEL_LIMIT', '20'))
_usage = {'day': '', 'counts': {}}

def _today() -> str:
    return time.strftime('%Y-%m-%d', time.gmtime())

def _reset_if_new_day() -> None:
    day = _today()
    if _usage['day'] != day:
        _usage['day'] = day
        _usage['counts'] = {}

def take_model_call(client_ip: str) -> bool:
    """Count one model call for this visitor. False means the daily cap is reached."""
    _reset_if_new_day()
    used = _usage['counts'].get(client_ip, 0)
    if used >= DAILY_MODEL_LIMIT:
        return False
    _usage['counts'][client_ip] = used + 1
    return True

def client_ip_of(request: WebRequest) -> str:
    forwarded = (request.headers.get('x-forwarded-for') or '').split(',')[0].strip()
    return forwarded or (request.client.host if request.client else 'unknown')
class State(TypedDict, total=False):
    event: dict
    peers: list
    findings: Annotated[list, add]
    audit: dict
    report: str
    mode: str
    allow_model: bool

def retrieve(s):
    e=s['event']
    ranked=sorted((x for x in EVENTS if x != e), key=lambda x: math.hypot((x['magnitude']-e['magnitude'])/0.5, (math.log1p(x['depth_km'])-math.log1p(e['depth_km']))))
    return {'peers':ranked[:3]}

def specialist(name, question, missing):
    def run(s):
        e=s['event']
        return {'findings':[{'agent':name,'observation':question(e),'source':e['source'],'missing':missing,'status':'review required'}]}
    return run

def audit(s):
    valid=all(f['source']==s['event']['source'] for f in s['findings'])
    return {'audit':{'citations_valid':valid,'specialists':len(s['findings']),'missing_fields':sum(len(f['missing']) for f in s['findings']),'approved':False}}

def synthesis(s):
    e=s['event']
    report=f"Historical event: {e['name']}, {e['date']}, magnitude {e['magnitude']}, depth {e['depth_km']} km. Four specialist checks identify evidence gaps; no current resource availability or operational actions verified."
    mode='deterministic'
    key=os.getenv('GEMINI_API_KEY')
    if key and not s.get('allow_model', True):
        mode='deterministic (model skipped for today: daily limit reached)'
    elif key and s['audit']['citations_valid']:
        try:
            model=os.getenv('GEMINI_MODEL','gemini-2.5-flash-lite')
            payload={'contents':[{'parts':[{'text':'Summarize this historical earthquake evidence in concise neutral prose. Do not invent facts, issue operational instructions, or claim resource availability. Explicitly mention gaps. '+json.dumps({'event':e,'findings':s['findings']})}]}]}
            response=httpx.post(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',headers={'x-goog-api-key':key},json=payload,timeout=20)
            response.raise_for_status()
            report=response.json()['candidates'][0]['content']['parts'][0]['text'];mode='gemini-unreviewed'
        except (httpx.HTTPError,KeyError,IndexError,ValueError):
            mode='deterministic-fallback'
    return {'report':report,'mode':mode}

g=StateGraph(State)
g.add_node('retrieve',retrieve)
agents={
'hazard':specialist('Hazard',lambda e:f"Recorded magnitude {e['magnitude']}; depth {e['depth_km']} km.",['local shaking','aftershock forecast']),
'medical':specialist('Medical',lambda e:'Event catalog cannot establish hospital capacity or casualty totals.',['hospital capacity','verified casualties']),
'logistics':specialist('Logistics',lambda e:'Event catalog does not establish road or supply availability.',['road closures','inventory']),
'communications':specialist('Communications',lambda e:f"Historical catalog timestamp: {e['date']}.",['official situation report','communications status'])}
g.add_edge(START,'retrieve')
for name,fn in agents.items():
    g.add_node(name,fn);g.add_edge('retrieve',name)
g.add_node('audit',audit);g.add_edge(list(agents),'audit')
g.add_node('synthesis',synthesis);g.add_edge('audit','synthesis');g.add_edge('synthesis',END)
workflow=g.compile()
app=FastAPI(title='CrisisOps historical research API',docs_url='/docs',redoc_url=None)
class Request(BaseModel):
    event_index:int=Field(ge=0)
@app.get('/')
def home(): return FileResponse(ROOT/'index.html')
@app.get('/api/events')
def events(): return EVENTS
@app.get('/api/health')
def health(): return {'status':'ok','records':len(EVENTS),'llm_configured':bool(os.getenv('GEMINI_API_KEY'))}
@app.post('/api/analyze')
def analyze(req:Request, request: WebRequest):
    if req.event_index>=len(EVENTS): raise HTTPException(404,'Event not found')
    allow_model=True
    if os.getenv('GEMINI_API_KEY'): allow_model=take_model_call(client_ip_of(request))
    start=time.perf_counter()
    result=workflow.invoke({'event':EVENTS[req.event_index],'findings':[],'allow_model':allow_model})
    return {**result,'elapsed_ms':round((time.perf_counter()-start)*1000,2),'disclaimer':'Retrospective research only; not emergency response guidance.'}
