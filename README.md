# CrisisOps - Multi-agent historical disaster intelligence

Four specialist agents read the same ten historical USGS earthquake records and report separately on hazard, medical, logistics and communications evidence. An audit step then checks that every finding traces to the record it cites, each specialist has to state what it could not find, and nothing is marked approved: every report leaves the pipeline in a human review state.

The data is a manually transcribed snapshot of ten real USGS ComCat events, not simulated events. Fields not published in the selected sources remain unknown. No live hospital, weather, communications or supply data is represented.

## Architecture

```mermaid
flowchart TD
 UI[Research interface] --> API[FastAPI validation]
 API --> R[Historical nearest-neighbor retrieval]
 R --> H[Hazard specialist]
 R --> M[Medical evidence specialist]
 R --> L[Logistics evidence specialist]
 R --> C[Communications specialist]
 H --> A[Evidence audit]
 M --> A
 L --> A
 C --> A
 A --> S[Optional Gemini synthesis]
 S --> G[Human review required]
 G --> UI
```

Actual LangGraph fan-out/fan-in execution. The retrieval node computes distances using normalized magnitude and log depth. Four specialist nodes run in parallel, output provenance and explicit omissions, then merge through a reducer. Audit verifies source identity, not factual truth. All reports remain unapproved. With no key, synthesis uses a deterministic summary; with a configured key, the Gemini output is explicitly unreviewed and falls back on API errors. Specialists are rule-based, not independently trained neural models. No operational dispatch, route or capacity estimates.

## Run locally

```sh
python -m pip install -r requirements.txt
python -m pytest -q
python -m uvicorn backend:app --port 7861
```

Visit http://127.0.0.1:7861. Developer API documentation is at /docs, not linked in the user interface. Set GEMINI_API_KEY in the deployment environment (never in Git). Optional GEMINI_MODEL selects a compatible Gemini model. Protect any public model-backed endpoint with authentication and request quotas before turning on a key.

## Data provenance

- USGS Nepal: https://earthquake.usgs.gov/earthquakes/eventpage/us20002926
- USGS Turkey-Syria: https://earthquake.usgs.gov/earthquakes/eventpage/us6000jllz
- USGS Taiwan: https://earthquake.usgs.gov/earthquakes/eventpage/us7000m9g4
- USGS Haiti: https://earthquake.usgs.gov/earthquakes/eventpage/us6000f65h
- USGS 2021 M7+ catalog: https://earthquake.usgs.gov/earthquakes/browse/m7-world.php?year=2021

## API contracts

GET /api/events lists the curated dataset. GET /api/health reports configuration. POST /api/analyze accepts {"event_index":0}, returns event, three nearest historical peers, four reports, audit, synthesis mode and elapsed milliseconds. Invalid index returns 404; invalid type or negative index returns 422.

## Evaluation

Ten recorded cases individually tested for citation identity, four-agent merge, missing evidence disclosure, human review state and retrieval. Two additional tests cover invalid inputs and service health. This is functional verification, not disaster prediction accuracy or professional validation. Gemini calls require separately configured credentials. No claim of live disaster forecasting.

## Deployment

Local development only until hosted and verified. Vercel deployment requires checking Python runtime/package size, execution limits and secret handling; do not enable a public LLM key without a quota.
