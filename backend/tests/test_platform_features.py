import json
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.agents.llm_client import llm_helper
from app.agents.supervisor import supervisor
from app.main import app
from app.providers.cyclone_lightning_provider import CycloneLightningProvider
from app.rag import knowledge_retriever

client = TestClient(app)


def test_hybrid_retriever_ranks_relevant_passages():
    cases = {
        "when is the monsoon fishing ban on the east coast": "reg_monsoon_ban",
        "what is a thermal front": "sci_thermal_fronts",
        "kattumaran wave height limit": "sea_vessel_thresholds",
        "olive ridley turtle nesting rules odisha": "reg_gahirmatha",
        "okubo weiss eddy": "sci_eddies",
    }
    for q, expected in cases.items():
        ids = [r["id"] for r in knowledge_retriever.search(q, k=3)]
        assert expected in ids, (q, ids)
    assert knowledge_retriever.search("capital of france", k=3) == []


def test_extractive_answer_cites_passages():
    passages = knowledge_retriever.search("fishing ban east coast", k=3)
    ans = llm_helper.extractive_knowledge_answer("When is the fishing ban on the east coast?", passages)
    assert "15 April" in ans and "[K1]" in ans


def test_knowledge_question_intent_and_citations():
    resp = supervisor.process_query("What is the fishing ban period on the east coast?", log=False)
    assert resp.intent_category == "knowledge_qa"
    assert resp.citations and resp.citations[0]["id"] == "reg_monsoon_ban"
    assert "Live context" in resp.advisory_text
    assert any(s.agent == "KnowledgeRetrievalAgent" for s in resp.agent_trace)


def test_follow_up_knowledge_question_keeps_intent_in_session():
    sid = "test_followup_kq"
    first = supervisor.process_query("Where is the nearest PFZ near Rameswaram?", session_id=sid, region="palk_bay", log=False)
    assert "Rameswaram" in first.key_metrics["reference_harbor"]
    follow = supervisor.process_query("What is the monsoon fishing ban period on the east coast?", session_id=sid, region="palk_bay", log=False)
    assert follow.intent_category == "knowledge_qa"
    assert "Rameswaram" in follow.key_metrics["reference_harbor"]  # harbour context still carried over


def test_operational_queries_are_not_knowledge_questions():
    assert supervisor._classify_intent("What is the tide window at Paradeep?") != "knowledge_qa"
    assert supervisor._classify_intent("Where is the nearest safe PFZ today?") == "pfz_search"
    assert supervisor._classify_intent("Is it safe to go fishing tomorrow?") == "safety_weather_tide"


def test_gdacs_filter_ignores_past_cyclones():
    old = (datetime.now(timezone.utc) - timedelta(days=20)).strftime("%Y-%m-%dT%H:%M:%S")
    recent = (datetime.now(timezone.utc) - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S")
    assert CycloneLightningProvider._is_active_event({"iscurrent": "false", "todate": old}) is False
    assert CycloneLightningProvider._is_active_event({"iscurrent": "true", "todate": old}) is True
    assert CycloneLightningProvider._is_active_event({"iscurrent": False, "todate": recent}) is True


def test_streaming_endpoint_emits_trace_then_result():
    with client.stream("POST", "/api/query/stream", json={"query": "Tide and wave conditions near Kochi", "target_region": "arabian_sea"}) as r:
        assert r.status_code == 200
        events = [json.loads(line[6:]) for line in r.iter_lines() if line.startswith("data: ")]
    types = [e["type"] for e in events]
    assert types[0] == "start" and types[-1] == "result"
    agents = [e["step"]["agent"] for e in events if e["type"] == "trace"]
    assert agents[0] == "SupervisorAgent" and agents[-1] == "OutputSafetyRail"
    assert "KnowledgeRetrievalAgent" in agents
    assert "Kochi" in events[-1]["data"]["key_metrics"]["reference_harbor"]


def test_invalid_region_and_empty_query_rejected():
    assert client.post("/api/query", json={"query": "safe?", "target_region": "mars"}).status_code == 400
    assert client.post("/api/query", json={"query": "   "}).status_code == 400


def test_bulletin_human_in_the_loop_lifecycle():
    draft = client.post("/api/bulletins/draft", json={"region": "palk_bay", "vessel_class": "class_a"})
    assert draft.status_code == 200
    b = draft.json()
    assert b["status"] == "DRAFT" and "AUTHORITY BULLETIN" in b["body"]

    approved = client.post(f"/api/bulletins/{b['id']}/decision", json={"decision": "APPROVED", "officer": "Duty Officer"})
    assert approved.status_code == 200 and approved.json()["status"] == "APPROVED"
    again = client.post(f"/api/bulletins/{b['id']}/decision", json={"decision": "REJECTED", "officer": "Duty Officer"})
    assert again.status_code == 409
    assert any(x["id"] == b["id"] for x in client.get("/api/bulletins").json())


def test_feedback_and_stats():
    client.post("/api/query", json={"query": "Waves near Mumbai", "target_region": "konkan_karnataka"})
    assert client.post("/api/feedback", json={"query": "Waves near Mumbai", "rating": 1, "comment": "clear"}).status_code == 200
    assert client.post("/api/feedback", json={"query": "x", "rating": 5}).status_code == 422
    stats = client.get("/api/stats").json()
    assert stats["total_queries"] >= 1
    assert stats["feedback"]["count"] >= 1


def test_kb_and_overview_endpoints():
    kb = client.get("/api/kb").json()
    assert len(kb["documents"]) >= 25
    res = client.get("/api/kb/search", params={"q": "port warning signals"}).json()
    assert res["results"][0]["id"] == "met_port_signals"

    ov = client.get("/api/overview").json()
    assert len(ov["sectors"]) == 7
    assert sum(ov["counts"].values()) == 7
    assert all(s["verdict"] in ("SAFE", "CAUTION", "NO-GO", "UNKNOWN") for s in ov["sectors"])
