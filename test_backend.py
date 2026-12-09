from fastapi.testclient import TestClient
from backend import app, EVENTS
import pytest
client=TestClient(app)
@pytest.mark.parametrize('i',range(len(EVENTS)))
def test_historical_event(i,monkeypatch):
    monkeypatch.delenv('GEMINI_API_KEY',raising=False)
    r=client.post('/api/analyze',json={'event_index':i})
    assert r.status_code==200
    x=r.json()
    assert x['event']==EVENTS[i]
    assert x['audit']=={'citations_valid':True,'specialists':4,'missing_fields':8,'approved':False}
    assert len(x['peers'])==3 and x['event'] not in x['peers']
    assert x['mode']=='deterministic'
def test_invalid():
    assert client.post('/api/analyze',json={'event_index':999}).status_code==404
    assert client.post('/api/analyze',json={'event_index':-1}).status_code==422
def test_health():
    assert client.get('/api/health').json()['records']==10
    assert client.get('/').status_code==200
