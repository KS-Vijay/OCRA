from fastapi.testclient import TestClient

from app.agents.llm_client import llm_helper
from app.main import app


client = TestClient(app)


def test_health_and_kg_endpoints():
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "healthy"
    assert body["kg_nodes"] >= 18

    kg = client.get("/api/kg/graph")
    assert kg.status_code == 200
    assert len(kg.json()["nodes"]) >= 18


def test_auto_lid_indian_scripts():
    assert llm_helper.detect_language("விசாகப்பட்டினம் அருகில் மீன் பிடிக்கலாமா?", "auto") == "ta"
    assert llm_helper.detect_language("విశాఖపట్నం వద్ద అలల ఎత్తు ఎంత?", "auto") == "te"
    assert llm_helper.detect_language("കൊച്ചി തീരത്ത് നാളെ സുരക്ഷിതമാണോ?", "auto") == "ml"
    assert llm_helper.detect_language("कल समुद्र में जाना सुरक्षित है क्या?", "auto") == "hi"
    assert llm_helper.detect_language("વેરાવળ દરિયામાં માછીમારી સુરક્ષિત છે?", "auto") == "gu"
    assert llm_helper.detect_language("मुंबई किनारी मासेमारी सुरक्षित आहे का?", "auto") == "mr"
    assert llm_helper.detect_language("ಮಂಗಳೂರು ಸಮುದ್ರದಲ್ಲಿ ಮೀನುಗಾರಿಕೆ ಸುರಕ್ಷಿತವೇ?", "auto") == "kn"
    assert llm_helper.detect_language("ପାରାଦୀପ ସମୁଦ୍ରରେ ମାଛ ଧରିବା ନିରାପଦ କି?", "auto") == "or"
    assert llm_helper.detect_language("দীঘা উপকূলে মাছ ধরা নিরাপদ কি?", "auto") == "bn"
    assert llm_helper.detect_language("Where is the nearest tuna zone today?", "auto") == "en"

    # Verify native deterministic templates + localized species/verdict/tide for all 9 coastal languages
    sample_facts = {
        "verdict": "SAFE", "harbor": "Harbor", "landmark": "Light", "distance_km": 20.0,
        "bearing": "90° (E)", "wave_hs_m": 1.1, "wind_kt": 12.0,
        "species_list": ["King Seer / Vanjaram"], "tide_phase": "Flood (Rising)",
        "next_high_time": "14:30", "next_high_m": 1.1, "next_low_time": "20:45", "next_low_m": 0.2,
    }
    expected_fish_tokens = {
        "ta": "வஞ்சிரம்", "te": "వంజరం", "ml": "നെയ്മീൻ", "hi": "सुरमई",
        "gu": "સુરમઈ", "mr": "सुरमई", "kn": "ಅಂಜಲ್", "or": "ସୁରମଇ", "bn": "সুরমাই",
    }
    for lang, fish_tok in expected_fish_tokens.items():
        out = llm_helper._deterministic_template(lang, sample_facts)
        assert "SAFE" in out and "20.0" in out and fish_tok in out and "14:30" in out


def test_multiturn_session_and_proactive_alerts():
    # Turn 1: Specify Kochi + Canoe
    r1 = client.post("/api/query", json={
        "query": "Where is the nearest tuna zone off Kochi for my canoe?",
        "persona": "fisherman",
        "language": "auto",
    })
    assert r1.status_code == 200
    d1 = r1.json()
    sid = d1["session_id"]
    assert d1["vessel_class"] == "class_a"
    assert "Kochi" in d1["key_metrics"]["reference_harbor"]
    assert d1["tide_summary"] is not None
    assert d1["forecast_series"] is not None
    assert len(d1["provenance"]) >= 3

    # Turn 2: Follow-up omitting harbor & boat class -> inherits Kochi + class_a + tomorrow window
    r2 = client.post("/api/query", json={
        "session_id": sid,
        "query": "What about tomorrow morning?",
        "persona": "fisherman",
        "language": "en",
    })
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["vessel_class"] == "class_a"
    assert "Kochi" in d2["key_metrics"]["reference_harbor"]

    # Proactive GPS geofence alert near Palk Bay IMBL
    alerts = client.get("/api/alerts", params={
        "region": "palk_bay",
        "vessel_class": "class_b",
        "lon": 79.53,
        "lat": 9.40,
    })
    assert alerts.status_code == 200
    a_list = alerts.json()["alerts"]
    assert any(a["type"] == "GEOFENCE_IMBL" for a in a_list)


def test_layers_and_simulation():
    layers = client.get("/api/layers", params={"region": "bay_of_bengal", "vessel_class": "class_c"})
    assert layers.status_code == 200
    ldata = layers.json()
    assert ldata["geojson"]["type"] == "FeatureCollection"
    assert len(ldata["forecast_series"]["time"]) > 10
    agencies = [p["agency"] for p in ldata["provenance"]]
    assert any("MOSDAC" in a or "NASA JPL" in a for a in agencies)

    sim = client.post("/api/simulate", json={
        "scenario_type": "sst_warming",
        "intensity_delta": 1.5,
        "target_region": "bay_of_bengal",
        "vessel_class": "class_b",
    })
    assert sim.status_code == 200
    assert sim.json()["simulation_impact"]["mean_sst_shift"] == "+1.5°C"


def test_conditional_langgraph_guardrails_and_recovery(monkeypatch):
    # 1. Input Guardrail blocks off-topic non-marine query
    off = client.post("/api/query", json={
        "query": "Write a Python quicksort sorting recipe for biryani",
        "persona": "fisherman",
    })
    assert off.status_code == 200
    off_body = off.json()
    assert off_body["intent_category"] == "out_of_scope"
    assert off_body["key_metrics"]["guardrail_triggered"] is True
    assert any(t["agent"] == "InputGuardrail" for t in off_body["agent_trace"])

    # 2. Valid query verifies selective dispatch + OutputSafetyRail
    safe_q = client.post("/api/query", json={
        "query": "Is sea weather safe near Chennai harbor?",
        "persona": "authority",
        "target_region": "bay_of_bengal",
    })
    assert safe_q.status_code == 200
    sq = safe_q.json()
    assert any(t["agent"] == "OutputSafetyRail" for t in sq["agent_trace"])
    assert any(s["operator"] == "MarineHazardBuffer" and s["status"] == "executed" for s in sq["task_dag"])

    # 3. Replan recovery retries cleanly once on transient DataRetrievalAgent failure
    from app.agents.supervisor import supervisor
    orig_retrieve = supervisor.data_retrieval_agent.retrieve
    calls = {"n": 0}

    def flaky_retrieve(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("Simulated transient provider timeout")
        return orig_retrieve(*args, **kwargs)

    monkeypatch.setattr(supervisor.data_retrieval_agent, "retrieve", flaky_retrieve)
    rec = client.post("/api/query", json={
        "query": "Show PFZ near Vizag",
        "persona": "fisherman",
        "target_region": "bay_of_bengal",
    })
    assert rec.status_code == 200
    assert calls["n"] == 2
    assert any(t["action"] == "Replan & Retry Retrieval" for t in rec.json()["agent_trace"])
