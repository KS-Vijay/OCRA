// § 02 Advisory console: map, forecast scrubber, streamed multi-agent conversation, at-sea cockpit.
(function () {
    const { $, $$, el, api, apiStream, state, setState, toast, renderMarkdown, verdictChip, localVerdict, speak, store } = ORCA;

    let map;
    const groups = {};
    let latest = null;          // last layers/query payload driving map + cockpit
    let latestVoice = { text: "", lang: "en" };
    let busy = false;
    let gpsWatchId = null;
    let layerReq = 0;

    const PROMPTS = {
        fisherman: [
            "Where is the nearest safe fishing zone today?",
            "Is it safe for my boat tomorrow morning?",
            "When is the next high tide and is the bar crossing safe?",
            "What are the wave height limits for my boat?",
        ],
        authority: [
            "Which zones should be avoided due to hazards or boundaries?",
            "Are there any cyclone or lightning alerts for this sector?",
            "Check sea state and fleet exposure for tomorrow evening",
            "Explain the port warning signals used during storms",
        ],
        researcher: [
            "Analyse SST fronts, eddies and chlorophyll in this sector",
            "Why has fish productivity declined in this region?",
            "What does the Okubo-Weiss parameter measure?",
            "Show the safest route avoiding IMBL and protected areas",
        ],
    };

    const AGENT_STEP = {
        InputGuardrail: "SupervisorAgent",
        SupervisorAgent: "SupervisorAgent",
        DataRetrievalAgent: "DataRetrievalAgent",
        SpatialAnalysisAgent: "SpatialAnalysisAgent",
        KnowledgeRetrievalAgent: "KnowledgeRetrievalAgent",
        PersonaAdvisoryAgent: "PersonaAdvisoryAgent",
        OutputSafetyRail: "OutputSafetyRail",
    };

    // ------------------------------------------------------------------ init
    function init() {
        map = ORCA.baseMap("map", { center: [17.7, 83.6], zoom: 8 });
        ["pfz_zone", "safe_route", "thermal_front", "chlorophyll_plume", "hazard_zone", "limits", "harbor"].forEach((k) => {
            groups[k] = L.featureGroup().addTo(map);
        });

        ORCA.fillRegionSelect($("#regionSelect"), state.region);
        $("#regionSelect").addEventListener("change", (e) => {
            setState({ region: e.target.value });
            loadLayers(true);
        });
        $("#vesselSelect").value = state.vessel;
        $("#vesselSelect").addEventListener("change", (e) => {
            setState({ vessel: e.target.value });
            loadLayers(false);
        });

        $$("#personaSeg button").forEach((b) => b.addEventListener("click", () => setPersona(b.dataset.persona)));
        setPersona(state.persona, true);

        $$("#layerPanel input").forEach((cb) => cb.addEventListener("change", () => {
            const g = groups[cb.dataset.layer];
            if (!g) return;
            cb.checked ? map.addLayer(g) : map.removeLayer(g);
        }));

        const range = $("#hourRange");
        range.addEventListener("input", () => { $("#hourValue").textContent = hourLabel(Number(range.value)); });
        range.addEventListener("change", () => loadLayers(false));

        $("#chatForm").addEventListener("submit", (e) => {
            e.preventDefault();
            const q = $("#userInput").value.trim();
            if (q) submit(q);
        });
        $("#userInput").addEventListener("keydown", (e) => {
            if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#chatForm").requestSubmit(); }
        });
        $("#newSessionBtn").addEventListener("click", () => {
            setState({ sessionId: null });
            $("#chatLog").append(el("p", { class: "msg-note", text: "— New session started; previous context cleared —" }));
            scrollChat();
        });

        initVoice();
        $("#exportGeoBtn").addEventListener("click", exportGeoJSON);
        $("#cockpitBtn").addEventListener("click", openCockpit);
        $("#cockpitClose").addEventListener("click", closeCockpit);
        $("#gpsBtn").addEventListener("click", toggleGps);
        $("#speakBtn").addEventListener("click", () => {
            if (!speak(latestVoice.text, latestVoice.lang)) toast("Speech is not available in this browser.");
        });
        buildDialTicks();

        document.addEventListener("orca:state", (e) => {
            if ("language" in e.detail) renderChips();
        });
        window.addEventListener("offline", () => {
            toast("Connection lost. Showing the last saved advisory; boundary watch keeps working offline.");
            if (state.persona === "fisherman" && document.body.dataset.view === "console") openCockpit();
        });
    }

    function show(params) {
        const r = params && params.get("region");
        if (r && r !== state.region && state.regions.some((x) => x.id === r)) {
            setState({ region: r });
            $("#regionSelect").value = r;
            loadLayers(true);
        } else if (!latest) {
            loadLayers(true);
        }
        setTimeout(() => map.invalidateSize(), 60);
        if (params && params.get("cockpit") === "1") openCockpit();
    }

    function setPersona(p, silent) {
        setState({ persona: p });
        document.body.dataset.persona = p;
        $$("#personaSeg button").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.persona === p)));
        renderChips();
        if (!silent) {
            $("#chatLog").append(el("p", { class: "msg-note", text: `— Persona: ${{ fisherman: "Fisher", authority: "Port authority", researcher: "Researcher" }[p]} —` }));
            scrollChat();
        }
    }

    function renderChips() {
        const box = $("#promptChips");
        if (!box) return;
        box.replaceChildren(...PROMPTS[state.persona].map((q) =>
            el("button", { type: "button", class: "chip-btn", text: q, onclick: () => submit(q) })));
    }

    const hourLabel = (h) => (h === 0 ? "Now" : `+${h} h`);

    // ---------------------------------------------------------------- layers
    async function loadLayers(fit) {
        const req = ++layerReq;
        const hour = Number($("#hourRange").value);
        $("#mapTitle").textContent = ORCA.regionLabel(state.region);
        $("#mapTime").textContent = "loading…";
        try {
            const data = await api(`/api/layers?region=${state.region}&vessel_class=${state.vessel}&hour_offset=${hour}`);
            if (req !== layerReq) return;
            applyData({
                geojson: data.geojson,
                key_metrics: data.key_metrics,
                tide_summary: data.tide_summary,
                safe_route: data.safe_route,
                alerts: data.alerts,
                provenance: data.provenance,
                target_time: data.target_time,
            }, fit);
            store.set(`bundle_${state.region}`, { savedAt: Date.now(), data: latest });
        } catch (e) {
            if (req !== layerReq) return;
            const cached = store.get(`bundle_${state.region}`, null);
            if (cached) {
                applyData(cached.data, fit);
                $("#mapTime").textContent = `offline copy · ${new Date(cached.savedAt).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false })}`;
                toast("Live data unavailable; showing the last saved copy for this sector.");
            } else {
                $("#mapTime").textContent = "unavailable";
                toast(`Could not load sector layers: ${e.message}`);
            }
        }
    }

    function applyData(d, fit) {
        latest = d;
        const bounds = ORCA.renderOceanLayers(groups, d.geojson);
        if (fit && bounds.isValid()) map.fitBounds(bounds.pad(0.35), { maxZoom: 9 });
        else if (fit) {
            const r = state.regions.find((x) => x.id === state.region);
            if (r) map.fitBounds([[r.bbox[1], r.bbox[0]], [r.bbox[3], r.bbox[2]]]);
        }
        const km = d.key_metrics || {};
        const status = km.go_nogo_status || "UNKNOWN";
        $("#mapVerdict").replaceChildren(el("span", { class: `stamp v-${status}`, text: localVerdict(status) }));
        $("#mWave").textContent = String(km.wave_hs_m || "—").replace(/\s*\(.*\)/, "");
        $("#mWind").textContent = km.wind_knots || "—";
        $("#mSst").textContent = km.sst_core_temp || "—";
        const light = $("#mLight");
        light.textContent = km.lightning_risk || "—";
        light.className = km.lightning_risk ? `risk-${km.lightning_risk}` : "";
        const tide = d.tide_summary;
        $("#mTide").textContent = tide && tide.next_high_tide ? `↑ ${String(tide.next_high_tide.time).slice(11, 16)}` : "—";
        $("#mPfz").textContent = km.safe_pfz_count !== undefined ? `${km.safe_pfz_count}/${km.active_pfz_count ?? "—"}` : "—";
        if (d.target_time) $("#mapTime").textContent = `valid ${String(d.target_time).replace("T", " ").slice(0, 16)} UTC`;
        updateCockpit();
    }

    // ------------------------------------------------------------ conversation
    function scrollChat() {
        const log = $("#chatLog");
        log.scrollTop = log.scrollHeight;
    }

    function resetPipeline() {
        $$("#pipeline li").forEach((li) => li.classList.remove("done", "active", "error"));
        $("#pipeline li").classList.add("active");
    }

    function markStep(agent) {
        const key = AGENT_STEP[agent];
        if (!key) return;
        const items = $$("#pipeline li");
        const idx = items.findIndex((li) => li.dataset.agent === key);
        items.forEach((li, i) => {
            if (i <= idx) { li.classList.add("done"); li.classList.remove("active"); }
        });
        if (agent === "InputGuardrail") return;
        if (items[idx + 1]) items[idx + 1].classList.add("active");
    }

    async function submit(query) {
        if (busy) return;
        busy = true;
        $("#sendBtn").disabled = true;
        $("#userInput").value = "";

        $("#chatLog").append(el("div", { class: "msg msg-user" },
            el("span", { class: "meta", text: `YOU · ${state.persona.toUpperCase()} · ${ORCA.fmtTime()}` }), query));
        const thinking = el("div", { class: "thinking" }, el("i"), el("i"), el("i"), el("span", { text: "Supervisor is planning…" }));
        $("#chatLog").append(thinking);
        scrollChat();
        resetPipeline();

        const body = {
            query,
            session_id: state.sessionId,
            persona: state.persona,
            vessel_class: state.vessel,
            language: state.language,
            target_region: state.region,
        };

        let result = null;
        try {
            await apiStream("/api/query/stream", body, (ev) => {
                if (ev.type === "trace") {
                    markStep(ev.step.agent);
                    thinking.lastChild.textContent = `${ev.step.agent}: ${ev.step.action}`;
                    scrollChat();
                } else if (ev.type === "result") {
                    result = ev.data;
                } else if (ev.type === "error") {
                    throw new Error(ev.detail);
                }
            });
            if (!result) throw new Error("Stream ended without a result");
        } catch (streamErr) {
            try {
                result = await api("/api/query", { method: "POST", body });
            } catch (e) {
                thinking.remove();
                $$("#pipeline li.active").forEach((li) => { li.classList.remove("active"); li.classList.add("error"); });
                $("#chatLog").append(el("div", { class: "msg msg-system" },
                    el("p", {}, el("strong", { text: "ORCA could not complete this request. " }), e.message || String(streamErr))));
                busy = false;
                $("#sendBtn").disabled = false;
                scrollChat();
                return;
            }
        }

        thinking.remove();
        $$("#pipeline li").forEach((li) => { li.classList.remove("active"); li.classList.add("done"); });
        setState({ sessionId: result.session_id, detectedLang: result.detected_language });
        $("#chatLog").append(renderAdvisory(result, query));
        scrollChat();

        if (result.intent_category !== "out_of_scope") {
            applyData({
                geojson: result.spatial_data,
                key_metrics: result.key_metrics,
                tide_summary: result.tide_summary,
                safe_route: result.safe_route,
                alerts: result.alerts,
                provenance: result.provenance,
            }, true);
            store.set(`bundle_${state.region}`, { savedAt: Date.now(), data: latest });
        }
        busy = false;
        $("#sendBtn").disabled = false;
    }

    function renderAdvisory(r, query) {
        const km = r.key_metrics || {};
        const status = km.go_nogo_status || "UNKNOWN";
        const showVernacular = r.detected_language !== "en" && r.vernacular_text;
        const text = showVernacular ? r.vernacular_text : r.advisory_text;
        latestVoice = { text: r.voice_transcript || text, lang: r.detected_language };

        const head = el("div", { class: "advisory-head" },
            el("div", {},
                el("span", { class: "meta", text: `ORCA · ${String(r.intent_category).replace(/_/g, " ").toUpperCase()} · ${r.detected_language.toUpperCase()} · ${(r.execution_time_ms / 1000).toFixed(1)} s` }),
                el("strong", { text: km.reference_harbor && km.reference_harbor !== "N/A" ? km.reference_harbor : "Out of scope" })),
            verdictChip(status));

        const body = el("div", { class: "advisory-body", html: renderMarkdown(text, r.citations) });
        const parts = [head, body];

        if (r.llm_summary) {
            parts.push(el("div", { class: "ai-summary" },
                el("span", { class: "meta", text: "GROUNDED SUMMARY · LLM, CITED" }),
                el("div", { html: renderMarkdown(r.llm_summary, r.citations) })));
        }
        if (showVernacular && r.advisory_text && r.vernacular_text !== r.advisory_text) {
            parts.push(details("English original", el("div", { class: "advisory-body", html: renderMarkdown(r.advisory_text, r.citations) })));
        }
        if (r.citations && r.citations.length) {
            parts.push(details(`Evidence · ${r.citations.length} cited passage${r.citations.length > 1 ? "s" : ""}`,
                el("div", {}, ...r.citations.map((c) => el("div", { class: "evidence-item" },
                    el("div", {}, el("span", { class: "cite", text: c.ref }), " ", el("strong", { text: c.title })),
                    el("div", { class: "src", text: `${c.category} · ${c.source}` }),
                    el("div", { text: c.text }))))));
        }
        if (r.agent_trace && r.agent_trace.length) {
            const dag = (r.task_dag || []).map((t) => `${t.step}. ${t.operator} — ${t.status}`).join("\n");
            parts.push(details(`Reasoning trail · ${r.agent_trace.length} agent steps`,
                el("div", {},
                    el("ul", { class: "trace-list" }, ...r.agent_trace.map((s) =>
                        el("li", {}, el("span", { class: "trace-agent", text: `${s.timestamp} ${s.agent}` }), el("span", { text: s.thought })))),
                    dag ? el("p", { class: "sub-head", text: "Knowledge-graph task plan" }) : null,
                    dag ? el("pre", { class: "mono small", text: dag, style: "white-space:pre-wrap;margin:0" }) : null,
                    r.provenance && r.provenance.length ? el("p", { class: "sub-head", text: "Data provenance" }) : null,
                    el("div", { class: "prov-list" }, ...(r.provenance || []).map((p) =>
                        el("span", { class: `prov ${p.is_live ? "live" : "fallback"}`, title: `${p.dataset} · ${p.access_tier}${p.note ? " · " + p.note : ""}`, text: `${p.is_live ? "●" : "○"} ${p.agency}` }))))));
        }

        const fbUp = el("button", { type: "button", class: "mini-btn", text: "👍 Helpful" });
        const fbDown = el("button", { type: "button", class: "mini-btn", text: "👎 Not helpful" });
        const sendFb = async (rating, btn) => {
            if (btn.classList.contains("picked")) return;
            try {
                await api("/api/feedback", { method: "POST", body: { session_id: r.session_id, query, persona: state.persona, rating } });
                fbUp.disabled = fbDown.disabled = true;
                btn.classList.add("picked");
                toast("Thank you. Your feedback is part of the usability evaluation.");
            } catch (e) { toast(`Feedback not saved: ${e.message}`); }
        };
        fbUp.addEventListener("click", () => sendFb(1, fbUp));
        fbDown.addEventListener("click", () => sendFb(-1, fbDown));

        parts.push(el("div", { class: "advisory-foot" },
            el("button", { type: "button", class: "mini-btn", text: "🔊 Listen", onclick: () => { if (!speak(latestVoice.text, r.detected_language)) toast("Speech is not available in this browser."); } }),
            fbUp, fbDown,
            el("span", { class: "muted small", text: `live feeds ${Math.round((r.confidence_score || 0) * 100)}%` }),
            el("span", { class: "disclaimer", text: r.official_disclaimer })));

        return el("article", { class: "advisory", "aria-label": "ORCA advisory" }, ...parts);
    }

    function details(summary, content) {
        return el("details", { class: "evidence" }, el("summary", { text: summary }), el("div", { class: "evidence-body" }, content));
    }

    // ------------------------------------------------------------- voice input
    function initVoice() {
        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        const btn = $("#voiceBtn");
        if (!SR) { btn.hidden = true; return; }
        const rec = new SR();
        rec.interimResults = false;
        rec.continuous = false;
        rec.onresult = (e) => {
            const t = e.results[0][0].transcript;
            $("#userInput").value = t;
            submit(t);
        };
        rec.onend = () => btn.classList.remove("listening");
        rec.onerror = () => { btn.classList.remove("listening"); toast("Voice input stopped. Check microphone permission."); };
        btn.addEventListener("click", () => {
            rec.lang = ORCA.speechLang(state.language === "auto" ? "en" : state.language);
            btn.classList.add("listening");
            try { rec.start(); } catch { btn.classList.remove("listening"); }
        });
    }

    // ----------------------------------------------------------------- cockpit
    function buildDialTicks() {
        const g = $("#dialTicks");
        for (let a = 0; a < 360; a += 15) {
            const long = a % 45 === 0;
            const r1 = long ? 78 : 84;
            const rad = (a * Math.PI) / 180;
            const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
            line.setAttribute("x1", 100 + r1 * Math.sin(rad));
            line.setAttribute("y1", 100 - r1 * Math.cos(rad));
            line.setAttribute("x2", 100 + 90 * Math.sin(rad));
            line.setAttribute("y2", 100 - 90 * Math.cos(rad));
            line.setAttribute("stroke", long ? "#cbd5e1" : "#475569");
            line.setAttribute("stroke-width", long ? 2 : 1);
            g.append(line);
        }
    }

    function openCockpit() {
        $("#cockpit").hidden = false;
        document.body.style.overflow = "hidden";
        updateCockpit();
        $("#cockpitClose").focus();
    }

    function closeCockpit() {
        $("#cockpit").hidden = true;
        document.body.style.overflow = "";
        $("#cockpitBtn").focus();
    }

    function updateCockpit() {
        if (!latest) return;
        const km = latest.key_metrics || {};
        const status = km.go_nogo_status || "UNKNOWN";
        const v = $("#cockpitVerdict");
        v.textContent = localVerdict(status);
        v.className = `cockpit-verdict v-${status}`;
        const route = latest.safe_route || {};
        const t = ORCA.i18n();
        if (route.route_available && status !== "NO-GO") {
            const deg = parseFloat(String(route.initial_bearing));
            $("#dialNeedle").style.transform = `rotate(${Number.isFinite(deg) ? deg : 0}deg)`;
            $("#cockpitBearing").textContent = route.initial_bearing;
            $("#cockpitDistance").textContent = `${route.total_distance_km} km · ${route.waypoint_count} waypoints`;
            $("#cockpitFrom").textContent = route.landmark_reference || "Harbour";
        } else {
            $("#dialNeedle").style.transform = "rotate(0deg)";
            $("#cockpitBearing").textContent = t.cockpitHold || "HOLD";
            $("#cockpitDistance").textContent = t.cockpitRemain || "Remain in harbour";
            $("#cockpitFrom").textContent = km.reference_harbor || "—";
        }
        $("#cockpitSea").textContent = `${String(km.wave_hs_m || "—").replace(/\s*\(.*\)/, "")} / ${km.wind_knots || "—"}`;
        const tide = latest.tide_summary;
        $("#cockpitTide").textContent = tide && tide.next_high_tide ? `↑ ${String(tide.next_high_tide.time).slice(11, 16)} (${tide.next_high_tide.height_m} m)` : "—";
        $("#cockpitSync").textContent = `synced ${ORCA.fmtTime()} IST`;
        if (!latestVoice.text) {
            latestVoice = { text: `${km.reference_harbor || ""}. Status ${status}. Wave ${km.wave_hs_m || ""}. Wind ${km.wind_knots || ""}.`, lang: "en" };
        }
    }

    function toggleGps() {
        const box = $("#cockpitGps");
        const t = ORCA.i18n();
        if (gpsWatchId !== null) {
            navigator.geolocation.clearWatch(gpsWatchId);
            gpsWatchId = null;
            $("#gpsBtn").textContent = "📍 Start boundary watch";
            box.className = "cockpit-gps";
            box.textContent = "GPS boundary watch is off.";
            return;
        }
        if (!("geolocation" in navigator)) { box.textContent = "GPS is not available on this device."; return; }
        $("#gpsBtn").textContent = t.gpsStop || "⏹ Stop boundary watch";
        box.textContent = "Waiting for GPS fix…";
        gpsWatchId = navigator.geolocation.watchPosition(
            (pos) => checkGeofence(pos.coords.longitude, pos.coords.latitude),
            (err) => { box.textContent = `GPS: ${err.message || "no fix yet"}`; },
            { enableHighAccuracy: true, maximumAge: 5000, timeout: 20000 },
        );
    }

    /** Offline geofence check against the cached MPA polygons and IMBL lines (3 nm alert buffer). */
    function checkGeofence(lon, lat) {
        const box = $("#cockpitGps");
        const t = ORCA.i18n();
        const feats = (latest && latest.geojson && latest.geojson.features) || [];
        let minImblKm = Infinity;
        let mpaName = null;
        for (const f of feats) {
            if (f.properties.layer === "imbl") {
                const c = f.geometry.coordinates;
                for (let i = 0; i < c.length - 1; i++) minImblKm = Math.min(minImblKm, segKm(lon, lat, c[i], c[i + 1]));
            } else if (f.properties.layer === "mpa" && inRing(lon, lat, f.geometry.coordinates[0])) {
                mpaName = f.properties.name;
            }
        }
        const pos = `${lat.toFixed(4)}°N ${lon.toFixed(4)}°E`;
        if (mpaName || minImblKm <= 5.556) {
            const msg = mpaName
                ? `${t.gpsMpaAlarm || "Inside a protected area! Turn outward."} (${mpaName})`
                : `${t.gpsImblAlarm || "Near the international boundary! Turn shoreward."} ${(minImblKm / 1.852).toFixed(1)} nm`;
            box.className = "cockpit-gps alarm";
            box.textContent = `🚨 ${msg} · ${pos}`;
            if (!checkGeofence.lastAlarm || Date.now() - checkGeofence.lastAlarm > 30000) {
                checkGeofence.lastAlarm = Date.now();
                speak(msg, state.language === "auto" ? (state.detectedLang || "en") : state.language);
                if (navigator.vibrate) navigator.vibrate([400, 200, 400]);
            }
        } else {
            box.className = "cockpit-gps clear";
            const dist = Number.isFinite(minImblKm) ? ` · IMBL ${(minImblKm / 1.852).toFixed(1)} nm away` : "";
            box.textContent = `${t.gpsClear || "✅ Clear of boundaries"} · ${pos}${dist}`;
        }
    }

    function segKm(lon, lat, a, b) {
        const k = Math.cos(((lat + a[1] + b[1]) / 3) * Math.PI / 180);
        const ax = (a[0] - lon) * 111.32 * k, ay = (a[1] - lat) * 110.574;
        const bx = (b[0] - lon) * 111.32 * k, by = (b[1] - lat) * 110.574;
        const dx = bx - ax, dy = by - ay;
        const len = dx * dx + dy * dy;
        const tt = len === 0 ? 0 : Math.max(0, Math.min(1, -(ax * dx + ay * dy) / len));
        return Math.hypot(ax + tt * dx, ay + tt * dy);
    }

    function inRing(x, y, ring) {
        let inside = false;
        for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
            const [xi, yi] = ring[i], [xj, yj] = ring[j];
            if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
        }
        return inside;
    }

    function exportGeoJSON() {
        if (!latest || !latest.geojson) { toast("Nothing to export yet."); return; }
        const blob = new Blob([JSON.stringify(latest.geojson, null, 2)], { type: "application/geo+json" });
        const a = el("a", { href: URL.createObjectURL(blob), download: `orca_${state.region}_${state.vessel}.geojson` });
        document.body.append(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    }

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && !$("#cockpit").hidden) closeCockpit();
    });

    ORCA.views.console = { init, show };
})();
