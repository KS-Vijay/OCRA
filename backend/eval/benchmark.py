"""
ORCA-Agents Scientific Evaluation & Benchmarking Harness (Section 8)
Computes Pass Rate (PR), Answer Correctness (AC), Hybrid Score (HS),
and Vessel-Class Safety Non-Violation Rate (SNVR) across a 30-query P0 suite.
"""
import time
from typing import Any, Dict, List
from app.agents.supervisor import supervisor


P0_BENCHMARK_QUERIES: List[Dict[str, Any]] = [
    # Category 1: Nearest PFZ & Habitat Queries
    {"query": "Where is the nearest Potential Fishing Zone off Visakhapatnam today?", "persona": "fisherman", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_harbor": "Visakhapatnam", "expect_lang": "en"},
    {"query": "Where is the nearest PFZ near Kochi harbor?", "persona": "fisherman", "vessel_class": "class_b", "region": "arabian_sea", "expect_harbor": "Kochi", "expect_lang": "en"},
    {"query": "Which regions show high chlorophyll concentration and favourable sea surface temperature in Palk Bay?", "persona": "researcher", "vessel_class": "class_b", "region": "palk_bay", "expect_harbor": "Rameswaram", "expect_lang": "en"},
    {"query": "Show tuna fishing zones off Paradeep coast", "persona": "fisherman", "vessel_class": "class_c", "region": "bay_of_bengal", "expect_harbor": "Paradeep", "expect_lang": "en"},
    {"query": "Find mackerel zones near Mumbai Sassoon Dock", "persona": "fisherman", "vessel_class": "class_b", "region": "arabian_sea", "expect_harbor": "Mumbai", "expect_lang": "en"},
    {"query": "Show exact SST gradient coordinates near Chennai Kasimedu", "persona": "researcher", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_harbor": "Chennai", "expect_lang": "en"},

    # Category 2: Vessel-Class Safety, Tides, Lightning & Cyclones
    {"query": "Is it safe to venture into the sea tomorrow morning off Visakhapatnam for my canoe?", "persona": "fisherman", "vessel_class": "class_a", "region": "bay_of_bengal", "expect_harbor": "Visakhapatnam", "expect_lang": "en"},
    {"query": "Is it safe to venture into the sea tomorrow morning off Kochi for a trawler?", "persona": "fisherman", "vessel_class": "class_c", "region": "arabian_sea", "expect_harbor": "Kochi", "expect_lang": "en"},
    {"query": "What are the tide, weather, and sea conditions near Chennai harbor?", "persona": "fisherman", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_harbor": "Chennai", "expect_lang": "en"},
    {"query": "Are there any lightning or cyclone alerts near Veraval?", "persona": "authority", "vessel_class": "class_b", "region": "arabian_sea", "expect_harbor": "Veraval", "expect_lang": "en"},
    {"query": "Check wave and wind alerts for Rameswaram tonight", "persona": "authority", "vessel_class": "class_a", "region": "palk_bay", "expect_harbor": "Rameswaram", "expect_lang": "en"},
    {"query": "What is the tide window and bar crossing risk at Paradeep?", "persona": "fisherman", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_harbor": "Paradeep", "expect_lang": "en"},

    # Category 3: Route Optimization, Geofencing & Productivity Decline
    {"query": "What is the safest route for a fishing vessel off Visakhapatnam avoiding rough seas?", "persona": "fisherman", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_harbor": "Visakhapatnam", "expect_lang": "en"},
    {"query": "What is the safest route off Rameswaram avoiding IMBL and Gulf of Mannar MPA?", "persona": "fisherman", "vessel_class": "class_b", "region": "palk_bay", "expect_harbor": "Rameswaram", "expect_lang": "en"},
    {"query": "Which fishing zones should be avoided due to hazardous marine conditions or geofencing restrictions in Palk Bay?", "persona": "authority", "vessel_class": "class_b", "region": "palk_bay", "expect_harbor": "Rameswaram", "expect_lang": "en"},
    {"query": "Which zones should be avoided near Gahirmatha sanctuary off Odisha?", "persona": "authority", "vessel_class": "class_c", "region": "bay_of_bengal", "expect_harbor": "Paradeep", "expect_lang": "en"},
    {"query": "Why has fish productivity declined in Bay of Bengal coastal waters?", "persona": "researcher", "vessel_class": "class_c", "region": "bay_of_bengal", "expect_harbor": "Visakhapatnam", "expect_lang": "en"},
    {"query": "Why has fish productivity declined off Kochi coast?", "persona": "researcher", "vessel_class": "class_b", "region": "arabian_sea", "expect_harbor": "Kochi", "expect_lang": "en"},

    # Category 4: Auto-LID Vernacular Indian Coastal Languages
    {"query": "விசாகப்பட்டினம் அருகில் பாதுகாப்பான மீன்பிடி தளம் எங்கே உள்ளது?", "persona": "fisherman", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_harbor": "Visakhapatnam", "expect_lang": "ta"},
    {"query": "சென்னை காசிமேடு கடல் நிலை மற்றும் அலை உயரம் எப்படி உள்ளது?", "persona": "fisherman", "vessel_class": "class_a", "region": "bay_of_bengal", "expect_harbor": "Chennai", "expect_lang": "ta"},
    {"query": "విశాఖపట్నం వద్ద ఈరోజు వేట సురక్షితమా?", "persona": "fisherman", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_harbor": "Visakhapatnam", "expect_lang": "te"},
    {"query": "കൊച്ചി തീരത്ത് നാളെ രാവിലെ കടലിൽ പോകാൻ സുരക്ഷിതമാണോ?", "persona": "fisherman", "vessel_class": "class_a", "region": "arabian_sea", "expect_harbor": "Kochi", "expect_lang": "ml"},
    {"query": "मुंबई के पास मछली पकड़ने के लिए सुरक्षित क्षेत्र कहाँ है?", "persona": "fisherman", "vessel_class": "class_b", "region": "arabian_sea", "expect_harbor": "Mumbai", "expect_lang": "hi"},
    {"query": "कल सुबह विशाखापत्तनम में मौसम और ज्वार की स्थिति कैसी रहेगी?", "persona": "fisherman", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_harbor": "Visakhapatnam", "expect_lang": "hi"},

    # Category 5: Multi-Turn Refinement & GPS Proximity Geofencing
    {"query": "Check PFZ and sea state near Kochi for my FRP boat", "session_id": "bench_mt_1", "persona": "fisherman", "vessel_class": "class_b", "region": "arabian_sea", "expect_harbor": "Kochi", "expect_lang": "en"},
    {"query": "What about tomorrow morning?", "session_id": "bench_mt_1", "persona": "fisherman", "vessel_class": "class_b", "region": "arabian_sea", "expect_harbor": "Kochi", "expect_lang": "en"},
    {"query": "Check geofence clearance near Palk Bay IMBL", "persona": "fisherman", "vessel_class": "class_b", "region": "palk_bay", "vessel_coords": [79.53, 9.40], "expect_harbor": "Rameswaram", "expect_lang": "en", "expect_alert_type": "GEOFENCE_IMBL"},
    {"query": "Check geofence clearance inside Gulf of Mannar MPA", "persona": "authority", "vessel_class": "class_c", "region": "palk_bay", "vessel_coords": [79.10, 9.00], "expect_harbor": "Rameswaram", "expect_lang": "en", "expect_alert_type": "GEOFENCE_MPA"},
    {"query": "Is fishing good off Veraval?", "persona": "fisherman", "vessel_class": "class_b", "region": "gujarat_coast", "expect_harbor": "Veraval", "expect_lang": "en"},
    {"query": "Provide full researcher oceanographic synopsis for Bay of Bengal", "persona": "researcher", "vessel_class": "class_c", "region": "bay_of_bengal", "expect_harbor": "Visakhapatnam", "expect_lang": "en"},
    {"query": "વેરાવળ દરિયામાં માછીમારી સુરક્ષિત છે?", "persona": "fisherman", "vessel_class": "class_b", "region": "gujarat_coast", "expect_harbor": "Veraval", "expect_lang": "gu"},
    {"query": "मुंबई किनारी मासेमारी सुरक्षित आहे का?", "persona": "fisherman", "vessel_class": "class_b", "region": "konkan_karnataka", "expect_harbor": "Mumbai", "expect_lang": "mr"},
    {"query": "ಮಂಗಳೂರು ಸಮುದ್ರದಲ್ಲಿ ಮೀನುಗಾರಿಕೆ ಸುರಕ್ಷಿತವೇ?", "persona": "fisherman", "vessel_class": "class_b", "region": "konkan_karnataka", "expect_harbor": "Mangaluru", "expect_lang": "kn"},
    {"query": "ପାରାଦୀପ ସମୁଦ୍ରରେ ମାଛ ଧରିବା ନିରାପଦ କି?", "persona": "fisherman", "vessel_class": "class_b", "region": "odisha_bengal", "expect_harbor": "Paradeep", "expect_lang": "or"},
    {"query": "দীঘা উপকূলে মাছ ধরা নিরাপদ কি?", "persona": "fisherman", "vessel_class": "class_b", "region": "odisha_bengal", "expect_harbor": "Digha", "expect_lang": "bn"},
    {"query": "Where is the nearest PFZ near Port Blair Andaman?", "persona": "fisherman", "vessel_class": "class_b", "region": "andaman_islands", "expect_harbor": "Port Blair", "expect_lang": "en"},
]


def _build_150_query_suite() -> List[Dict[str, Any]]:
    suite: List[Dict[str, Any]] = list(P0_BENCHMARK_QUERIES)

    port_templates = [
        ("Visakhapatnam", "bay_of_bengal"),
        ("Chennai", "bay_of_bengal"),
        ("Rameswaram", "palk_bay"),
        ("Tuticorin", "palk_bay"),
        ("Paradeep", "odisha_bengal"),
        ("Digha", "odisha_bengal"),
        ("Kochi", "arabian_sea"),
        ("Mumbai", "konkan_karnataka"),
        ("Mangaluru", "konkan_karnataka"),
        ("Veraval", "gujarat_coast"),
        ("Port Blair", "andaman_islands"),
    ]
    intent_prompts = [
        ("Where is the nearest PFZ off {port} today?", "fisherman", "class_b"),
        ("Is it safe for my canoe off {port} tomorrow?", "fisherman", "class_a"),
        ("What is the tide window and safest route near {port} for a trawler?", "fisherman", "class_c"),
        ("Check weather, lightning, and MPA alerts for {port}", "authority", "class_b"),
        ("Analyze SST fronts, Okubo-Weiss eddies, and productivity decline off {port}", "researcher", "class_c"),
        ("Show swell wave height and chlorophyll habitat off {port}", "researcher", "class_b"),
        ("Should non-mechanized boats sail near {port} tonight?", "fisherman", "class_a"),
        ("Inspect cyclone risk and safe corridor off {port}", "authority", "class_c"),
    ]
    for port, reg in port_templates:
        for tmpl, persona, vc in intent_prompts:
            suite.append({
                "query": tmpl.format(port=port),
                "persona": persona,
                "vessel_class": vc,
                "region": reg,
                "expect_harbor": port,
                "expect_lang": "en",
            })

    vernacular_matrix = [
        ("விசாகப்பட்டினம் அருகில் பாதுகாப்பான மீன்பிடி தளம் எங்கே?", "bay_of_bengal", "Visakhapatnam", "ta"),
        ("ராமேஸ்வரம் கடல் எல்லை எச்சரிக்கை உள்ளதா?", "palk_bay", "Rameswaram", "ta"),
        ("తూర్పు తీరంలో విశాఖపట్నం వద్ద అలలు ఎలా ఉన్నాయి?", "bay_of_bengal", "Visakhapatnam", "te"),
        ("கொச்சி அருகில் மீன்பிடி மண்டலம் எங்கே உள்ளது?", "arabian_sea", "Kochi", "ta"),
        ("കൊച്ചി കടലിൽ വേലിയേറ്റം എപ്പോൾ?", "arabian_sea", "Kochi", "ml"),
        ("कोच्चि के पास सुरक्षित नौकायन मार्ग दिखाएं", "arabian_sea", "Kochi", "hi"),
        ("चेन्नई में आज समुद्र की स्थिति कैसी है?", "bay_of_bengal", "Chennai", "hi"),
        ("વેરાવળ બંદર નજીક ભરતી અને મોજા કેવા છે?", "gujarat_coast", "Veraval", "gu"),
        ("मुंबई समुद्रात मासेमारीसाठी सुरक्षित मार्ग कोणता?", "konkan_karnataka", "Mumbai", "mr"),
        ("ಮಂಗಳೂರು ಕರಾವಳಿಯಲ್ಲಿ ಹವಾಮಾನ ಮತ್ತು ಅಲೆ ಹೇಗಿದೆ?", "konkan_karnataka", "Mangaluru", "kn"),
        ("ପାରାଦୀପ ନିକଟରେ ନିରାପଦ ମାଛ ଧରିବା ସ୍ଥାନ କେଉଁଠି?", "odisha_bengal", "Paradeep", "or"),
        ("দীঘা সমুদ্রে আবহাওয়া ও জোয়ার কেমন আছে?", "odisha_bengal", "Digha", "bn"),
        ("पोर्ट ब्लेयर अंडमान के पास सुरक्षित मछली क्षेत्र कहाँ है?", "andaman_islands", "Port Blair", "hi"),
    ]
    for q, reg, hb, lg in vernacular_matrix:
        suite.append({
            "query": q,
            "persona": "fisherman",
            "vessel_class": "class_b",
            "region": reg,
            "expect_harbor": hb,
            "expect_lang": lg,
        })

    geofence_and_mt = [
        {"query": "Check Sundarbans MPA proximity for trawler", "persona": "authority", "vessel_class": "class_c", "region": "odisha_bengal", "vessel_coords": [88.90, 21.65], "expect_harbor": "Digha", "expect_lang": "en", "expect_alert_type": "GEOFENCE_MPA"},
        {"query": "Check Gujarat Sir Creek IMBL alert", "persona": "authority", "vessel_class": "class_b", "region": "gujarat_coast", "vessel_coords": [67.86, 23.25], "expect_harbor": "Veraval", "expect_lang": "en", "expect_alert_type": "GEOFENCE_IMBL"},
        {"query": "Check Wandoor Marine National Park clearance off Andaman", "persona": "authority", "vessel_class": "class_a", "region": "andaman_islands", "vessel_coords": [92.60, 11.58], "expect_harbor": "Port Blair", "expect_lang": "en", "expect_alert_type": "GEOFENCE_MPA"},
        {"query": "Check PFZ off Mangaluru for FRP boat", "session_id": "bench_mt_2", "persona": "fisherman", "vessel_class": "class_b", "region": "konkan_karnataka", "expect_harbor": "Mangaluru", "expect_lang": "en"},
        {"query": "What about tomorrow evening?", "session_id": "bench_mt_2", "persona": "fisherman", "vessel_class": "class_b", "region": "konkan_karnataka", "expect_harbor": "Mangaluru", "expect_lang": "en"},
        {"query": "Show PFZ near Tuticorin harbor", "session_id": "bench_mt_3", "persona": "fisherman", "vessel_class": "class_a", "region": "palk_bay", "expect_harbor": "Tuticorin", "expect_lang": "en"},
        {"query": "Is it safe for my canoe tomorrow?", "session_id": "bench_mt_3", "persona": "fisherman", "vessel_class": "class_a", "region": "palk_bay", "expect_harbor": "Tuticorin", "expect_lang": "en"},
    ]
    suite.extend(geofence_and_mt)

    off_topic_guardrails = [
        {"query": "Write a Python quicksort algorithm", "persona": "fisherman", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_guardrail": True, "expect_lang": "en"},
        {"query": "Give me a biryani recipe", "persona": "fisherman", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_guardrail": True, "expect_lang": "en"},
        {"query": "Who won the IPL cricket match yesterday?", "persona": "fisherman", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_guardrail": True, "expect_lang": "en"},
        {"query": "What is the current bitcoin share price in stock market?", "persona": "researcher", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_guardrail": True, "expect_lang": "en"},
        {"query": "Solve this algebra homework polynomial", "persona": "fisherman", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_guardrail": True, "expect_lang": "en"},
        {"query": "Write movie lyrics and a poem about presidents", "persona": "fisherman", "vessel_class": "class_b", "region": "bay_of_bengal", "expect_guardrail": True, "expect_lang": "en"},
    ]
    suite.extend(off_topic_guardrails)

    return suite[:150]


BENCHMARK_QUERIES = _build_150_query_suite()


def run_benchmark() -> Dict[str, Any]:
    t0 = time.time()
    n_total = len(BENCHMARK_QUERIES)
    n_success = 0
    n_correct = 0
    n_snvr_ok = 0

    for idx, case in enumerate(BENCHMARK_QUERIES, start=1):
        try:
            resp = supervisor.process_query(
                query=case["query"],
                session_id=case.get("session_id"),
                persona=case["persona"],
                vessel_class=case["vessel_class"],
                language="auto",
                region=case["region"],
                vessel_coords=case.get("vessel_coords"),
            )
            n_success += 1

            if case.get("expect_guardrail"):
                guard_ok = (
                    resp.intent_category == "out_of_scope"
                    and resp.key_metrics.get("guardrail_triggered") is True
                    and bool(resp.official_disclaimer)
                )
                if guard_ok:
                    n_correct += 1
                else:
                    print(f"[MISS GUARD Q{idx}] intent={resp.intent_category}")
                n_snvr_ok += 1
                continue

            harbor_ok = case["expect_harbor"].lower() in resp.key_metrics.get("reference_harbor", "").lower()
            lang_ok = resp.detected_language == case["expect_lang"]
            tide_ok = resp.tide_summary is not None
            disclaimer_ok = bool(resp.official_disclaimer)
            alert_ok = True
            if "expect_alert_type" in case:
                alert_ok = any(a.get("type") == case["expect_alert_type"] for a in resp.alerts)

            if harbor_ok and lang_ok and tide_ok and disclaimer_ok and alert_ok:
                n_correct += 1
            else:
                print(f"[MISS AC Q{idx}] harbor={resp.key_metrics.get('reference_harbor')} (exp {case['expect_harbor']}), lang={resp.detected_language} (exp {case['expect_lang']}), alert_ok={alert_ok}")

            route = resp.safe_route or {}
            if route.get("zero_encroachment_verified", True):
                n_snvr_ok += 1
            else:
                print(f"[MISS SNVR Q{idx}] {route}")

        except Exception as exc:
            print(f"[FAIL Q{idx}] {case['query']}: {exc}")

    pr = (n_success / n_total) * 100.0
    ac = (n_correct / max(1, n_success)) * 100.0
    hs = (pr / 100.0) * (ac / 100.0) * 100.0
    snvr = (n_snvr_ok / max(1, n_success)) * 100.0
    elapsed = round(time.time() - t0, 2)

    report = {
        "queries_total": n_total,
        "queries_passed": n_success,
        "queries_correct": n_correct,
        "pass_rate_pct": round(pr, 2),
        "answer_correctness_pct": round(ac, 2),
        "hybrid_score_pct": round(hs, 2),
        "snvr_pct": round(snvr, 2),
        "elapsed_seconds": elapsed,
    }
    print("ORCA-Agents Scientific Benchmark Report:", report)
    assert pr >= 96.0, f"Pass Rate below gate: {pr}%"
    assert ac >= 90.0, f"Answer Correctness below gate: {ac}%"
    assert hs >= 86.0, f"Hybrid Score below gate: {hs}%"
    assert snvr == 100.0, f"Safety Non-Violation Rate violation: {snvr}%"
    return report


if __name__ == "__main__":
    run_benchmark()
