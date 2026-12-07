// ORCA-Agents v2.0 Role-Adaptive & Dual-Mode Fisherman PWA Client
const API_BASE = (window.location.protocol === "file:" || ["3000", "5173", "5500"].includes(window.location.port))
    ? "http://127.0.0.1:8000"
    : "";

let map;
const layerGroups = {
    thermal_front: L.featureGroup(),
    chlorophyll_plume: L.featureGroup(),
    pfz_zone: L.featureGroup(),
    safe_route: L.featureGroup(),
    hazard_zone: L.featureGroup(),
    harbor: L.featureGroup(),
    mpa: L.featureGroup(),
    imbl: L.featureGroup(),
};

let currentRegion = "bay_of_bengal";
let currentPersona = "fisherman";
let currentVesselClass = localStorage.getItem("orca_vessel_class") || "class_b";
let currentLanguage = "auto";
let currentFishermanMode = "harbor"; // "harbor" | "at_sea"
let currentSessionId = localStorage.getItem("orca_session_id") || null;

let latestGeoJSON = null;
let latestOceanData = null;
let latestForecastSeries = null;
let latestDiagnostics = null;
let latestTideModel = "pyTMD";
let latestVoiceText = "";
let latestDetectedLang = "en";
let gpsWatchId = null;
const chartInstances = {};

function getActiveUiLang() {
    const lang = currentLanguage !== "auto" ? currentLanguage : (latestDetectedLang || "en");
    return (window.ORCA_I18N && window.ORCA_I18N[lang]) ? lang : "en";
}

function getI18n() {
    return (window.ORCA_I18N && window.ORCA_I18N[getActiveUiLang()]) || (window.ORCA_I18N && window.ORCA_I18N.en) || {};
}

function translateSpecies(speciesCsv) {
    const dict = getI18n().species || {};
    return String(speciesCsv || "")
        .split(",")
        .map((s) => {
            const k = s.trim();
            return dict[k] || k;
        })
        .join(", ");
}

function applyUILanguage() {
    const t = getI18n();
    if (!t.chartsBtn) return;
    document.querySelectorAll("[data-i18n]").forEach((el) => {
        const key = el.getAttribute("data-i18n");
        if (t[key]) el.textContent = t[key];
    });
    const chartsBtn = document.getElementById("chartsBtn");
    if (chartsBtn) chartsBtn.textContent = t.chartsBtn;
    const input = document.getElementById("userInput");
    if (input && t.inputPlaceholder) input.placeholder = t.inputPlaceholder;
    const sendBtn = document.getElementById("sendBtn");
    if (sendBtn && t.analyzeBtn) sendBtn.textContent = t.analyzeBtn;
    const gpsBtn = document.getElementById("gpsWatchBtn");
    if (gpsBtn) gpsBtn.textContent = gpsWatchId !== null ? t.gpsStop : t.gpsStart;
    const speakBtn = document.getElementById("cockpitSpeakBtn");
    if (speakBtn && t.cockpitSpeak) speakBtn.textContent = t.cockpitSpeak;
    applyRoleUI();
    if (latestOceanData) applyOceanState(latestOceanData);
}

const REGION_CENTERS = {
    bay_of_bengal: [17.7, 83.6, 8],
    palk_bay: [9.25, 79.35, 9],
    odisha_bengal: [20.7, 87.2, 8],
    arabian_sea: [10.0, 75.9, 8],
    konkan_karnataka: [18.8, 72.5, 8],
    gujarat_coast: [20.8, 70.1, 8],
    andaman_islands: [11.65, 92.8, 8],
};

document.addEventListener("DOMContentLoaded", () => {
    registerServiceWorker();
    initSavedPrefs();
    initMap();
    initEventListeners();
    loadInitialLayers();
});

function registerServiceWorker() {
    if ("serviceWorker" in navigator) {
        navigator.serviceWorker.register("sw.js").catch(() => {});
    }
}

function initSavedPrefs() {
    const vesselSelect = document.getElementById("vesselSelect");
    vesselSelect.value = currentVesselClass;
    applyRoleUI();
}

function applyRoleUI() {
    document.body.dataset.persona = currentPersona;
    document.body.dataset.fishermanMode = currentFishermanMode;

    const t = getI18n();
    const modeBtn = document.getElementById("fishermanModeBtn");
    const cockpit = document.getElementById("atSeaCockpit");
    if (currentPersona === "fisherman" && currentFishermanMode === "at_sea") {
        modeBtn.textContent = t.harborBtn || "⚓ Switch to Harbor Mode";
        cockpit.classList.remove("hidden");
    } else {
        modeBtn.textContent = t.onWaterBtn || "⛵ Switch to On-Water Mode";
        cockpit.classList.add("hidden");
    }
    if (map) {
        setTimeout(() => map.invalidateSize(), 150);
    }
}

function initMap() {
    const [lat, lon, zoom] = REGION_CENTERS[currentRegion];
    map = L.map("map", { center: [lat, lon], zoom, zoomControl: false });
    L.control.zoom({ position: "topright" }).addTo(map);
    loadOfflineCoastlineBase();
    L.tileLayer("https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
        attribution: "&copy; Esri, Open-Meteo, INCOIS, NOAA",
        maxZoom: 16,
    }).addTo(map);
    Object.values(layerGroups).forEach((g) => g.addTo(map));
}

async function loadOfflineCoastlineBase() {
    try {
        const res = await fetch("assets/india_coastline.geojson");
        if (!res.ok) return;
        const geo = await res.json();
        L.geoJSON(geo, {
            style: {
                color: "#38bdf8",
                weight: 1.5,
                opacity: 0.7,
                fillColor: "#0b1526",
                fillOpacity: 0.85,
            },
            interactive: false,
        }).addTo(map).bringToBack();
    } catch {}
}

function initEventListeners() {
    document.getElementById("regionSelect").addEventListener("change", (e) => {
        currentRegion = e.target.value;
        const [lat, lon, zoom] = REGION_CENTERS[currentRegion];
        map.flyTo([lat, lon], zoom, { duration: 1.2 });
        loadInitialLayers();
    });

    document.getElementById("personaSelect").addEventListener("change", (e) => {
        currentPersona = e.target.value;
        if (currentPersona !== "fisherman") currentFishermanMode = "harbor";
        applyRoleUI();
        addSystemMessage(`Switched persona to ${e.target.options[e.target.selectedIndex].text}.`);
    });

    document.getElementById("vesselSelect").addEventListener("change", (e) => {
        currentVesselClass = e.target.value;
        localStorage.setItem("orca_vessel_class", currentVesselClass);
        loadInitialLayers();
    });

    document.getElementById("languageSelect").addEventListener("change", (e) => {
        currentLanguage = e.target.value;
        applyUILanguage();
    });

    document.getElementById("fishermanModeBtn").addEventListener("click", () => {
        currentFishermanMode = currentFishermanMode === "harbor" ? "at_sea" : "harbor";
        applyRoleUI();
    });

    const toggleMap = {
        layerThermalFronts: "thermal_front",
        layerChlorophyll: "chlorophyll_plume",
        layerPFZ: "pfz_zone",
        layerSafeRoute: "safe_route",
        layerHazards: "hazard_zone",
        layerHarbors: ["harbor", "mpa", "imbl"],
    };
    Object.entries(toggleMap).forEach(([id, key]) => {
        document.getElementById(id).addEventListener("change", (e) => {
            const keys = Array.isArray(key) ? key : [key];
            keys.forEach((k) => (e.target.checked ? map.addLayer(layerGroups[k]) : map.removeLayer(layerGroups[k])));
        });
    });

    document.querySelectorAll(".chip-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
            const q = btn.getAttribute("data-query");
            document.getElementById("userInput").value = q;
            submitQuery(q);
        });
    });

    document.getElementById("chatForm").addEventListener("submit", (e) => {
        e.preventDefault();
        const input = document.getElementById("userInput");
        const q = input.value.trim();
        if (!q) return;
        submitQuery(q);
        input.value = "";
    });

    document.getElementById("clearChatBtn").addEventListener("click", () => {
        currentSessionId = null;
        localStorage.removeItem("orca_session_id");
        document.getElementById("chatMessages").replaceChildren();
        addSystemMessage("Started a fresh multi-turn session.");
    });

    // Native <dialog> Triggers
    document.getElementById("chartsBtn").addEventListener("click", () => {
        document.getElementById("chartsDialog").showModal();
        renderCharts();
    });
    document.getElementById("scenarioBtn").addEventListener("click", () => {
        document.getElementById("scenarioDialog").showModal();
    });
    document.getElementById("kgBtn").addEventListener("click", () => {
        document.getElementById("kgDialog").showModal();
        loadKnowledgeGraph();
    });
    document.getElementById("exportGeoBtn").addEventListener("click", exportGeoJSON);

    document.getElementById("deltaRange").addEventListener("input", (e) => {
        document.getElementById("deltaValueDisplay").textContent = `+${parseFloat(e.target.value).toFixed(1)} °C`;
    });
    document.getElementById("runSimulationBtn").addEventListener("click", runScenarioSimulation);

    document.getElementById("approveBroadcastBtn").addEventListener("click", () => {
        addSystemMessage("✅ Port Officer confirmed alert broadcast to coastal fisher cooperatives (Human-in-the-loop logged).");
    });

    document.getElementById("gpsWatchBtn").addEventListener("click", toggleGpsWatchdog);
    document.getElementById("cockpitSpeakBtn").addEventListener("click", () => {
        if (latestVoiceText) playVoiceAdvisory(latestVoiceText, latestDetectedLang);
    });

    // Web Speech API Voice Input
    const voiceBtn = document.getElementById("voiceInputBtn");
    if ("webkitSpeechRecognition" in window || "SpeechRecognition" in window) {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        const recognition = new SpeechRecognition();
        recognition.continuous = false;
        recognition.interimResults = false;
        voiceBtn.addEventListener("click", () => {
            recognition.lang = getSpeechLangCode(currentLanguage === "auto" ? "en" : currentLanguage);
            voiceBtn.style.color = "var(--primary-cyan)";
            recognition.start();
        });
        recognition.onresult = (event) => {
            const transcript = event.results[0][0].transcript;
            document.getElementById("userInput").value = transcript;
            submitQuery(transcript);
            voiceBtn.style.color = "inherit";
        };
        recognition.onerror = () => { voiceBtn.style.color = "inherit"; };
        recognition.onend = () => { voiceBtn.style.color = "inherit"; };
    } else {
        voiceBtn.style.display = "none";
    }

    // Auto-switch to At-Sea mode if device goes offline
    window.addEventListener("offline", () => {
        if (currentPersona === "fisherman") {
            currentFishermanMode = "at_sea";
            applyRoleUI();
            loadCachedTripBundle();
        }
    });
}

async function loadInitialLayers() {
    try {
        const res = await fetch(`${API_BASE}/api/layers?region=${currentRegion}&vessel_class=${currentVesselClass}`);
        if (!res.ok) throw new Error("Failed");
        const data = await res.json();
        applyOceanState(data);
        cacheTripBundle(data);
    } catch {
        loadCachedTripBundle();
    }
}

function applyOceanState(data) {
    latestOceanData = data;
    if (data.geojson || data.spatial_data) {
        latestGeoJSON = data.geojson || data.spatial_data;
        renderGeoJSONLayers(latestGeoJSON);
    }
    if (data.forecast_series) latestForecastSeries = data.forecast_series;
    if (data.diagnostics) latestDiagnostics = data.diagnostics;

    const t = getI18n();
    const km = data.key_metrics || {};
    document.getElementById("metricSST").textContent = km.sst_core_temp || "-- °C";
    document.getElementById("metricWave").textContent = km.wave_hs_m || "-- m";
    document.getElementById("metricWind").textContent = km.wind_knots || "-- kt";

    const tide = data.tide_summary;
    if (tide && tide.provenance && tide.provenance.dataset) {
        latestTideModel = String(tide.provenance.dataset).split(" ")[0] || "pyTMD";
    }
    if (tide && tide.next_high_tide) {
        const tShort = String(tide.next_high_tide.time || "").slice(11, 16) || "High";
        const phaseWord = tide.tide_phase.split(" ")[0];
        const phaseLoc = (t.tide && t.tide[phaseWord]) || phaseWord;
        document.getElementById("metricTide").textContent = `${phaseLoc} (${tShort})`;
        document.getElementById("cockpitTide").textContent = `${phaseLoc} • ${tShort}`;
    }

    updateProactiveBanner(km.go_nogo_status || "SAFE", data.alerts || [], data.provenance || []);
    updateAtSeaCockpit(km, data.safe_route, data.tide_summary);
}

function updateProactiveBanner(status, alerts, provenance) {
    const t = getI18n();
    const banner = document.getElementById("proactiveAlertBanner");
    const sevEl = document.getElementById("bannerSeverity");
    const msgEl = document.getElementById("bannerMessage");
    const staleEl = document.getElementById("stalenessBadge");

    banner.classList.remove("hidden", "caution", "safe");
    const locStatus = (t.verdict && t.verdict[status]) || status;
    if (status === "NO-GO") {
        sevEl.textContent = locStatus;
    } else if (status === "CAUTION") {
        banner.classList.add("caution");
        sevEl.textContent = locStatus;
    } else {
        banner.classList.add("safe");
        sevEl.textContent = locStatus;
    }

    msgEl.textContent = alerts.length > 0 ? alerts[0].message : `Conditions ${status} for ${currentVesselClass.toUpperCase()} operations.`;
    const anyStale = provenance.some((p) => p.is_stale);
    staleEl.textContent = anyStale ? "Cached / Fallback" : "Live Telemetry";
}

function updateAtSeaCockpit(km, route, tide) {
    const t = getI18n();
    const badge = document.getElementById("cockpitGoBadge");
    const status = km.go_nogo_status || "SAFE";
    badge.textContent = (t.verdict && t.verdict[status]) || status;
    badge.className = "go-badge " + (status === "NO-GO" ? "go-nogo" : status === "CAUTION" ? "go-caution" : "go-safe");

    document.getElementById("cockpitSeaState").textContent = `${km.wave_hs_m || "--"} / ${km.wind_knots || "--"}`;
    if (route && route.route_available) {
        document.getElementById("cockpitLandmark").textContent = route.landmark_reference || "Harbor";
        document.getElementById("cockpitBearing").textContent = route.initial_bearing;
        document.getElementById("cockpitDistance").textContent = `${route.total_distance_km} km (${route.waypoint_count} wpts)`;
    } else {
        document.getElementById("cockpitBearing").textContent = t.cockpitHold || "HOLD";
        document.getElementById("cockpitDistance").textContent = (route && route.reason) || t.cockpitRemain || "Remain in harbor";
    }
    document.getElementById("cockpitSyncLabel").textContent = `Synced ${getCurrentTime()}`;
}

function cacheTripBundle(data) {
    try {
        localStorage.setItem("orca_cached_bundle", JSON.stringify({ savedAt: new Date().toISOString(), data }));
    } catch {}
}

function loadCachedTripBundle() {
    try {
        const raw = localStorage.getItem("orca_cached_bundle");
        if (!raw) return;
        const parsed = JSON.parse(raw);
        applyOceanState(parsed.data);
        document.getElementById("stalenessBadge").textContent = `Offline (${parsed.savedAt.slice(11, 16)})`;
        document.getElementById("cockpitSyncLabel").textContent = `Cached ${parsed.savedAt.slice(11, 16)}`;
    } catch {}
}

function renderGeoJSONLayers(geojson) {
    Object.values(layerGroups).forEach((g) => g.clearLayers());
    (geojson.features || []).forEach((feature) => {
        const layerType = feature.properties.layer;
        const targetGroup = layerGroups[layerType === "eddy_core" ? "thermal_front" : layerType];
        if (!targetGroup) return;

        let layer = null;
        const p = feature.properties;
        if (layerType === "harbor") {
            const [lon, lat] = feature.geometry.coordinates;
            layer = L.circleMarker([lat, lon], { radius: 8, fillColor: "#3b82f6", color: "#fff", weight: 2, fillOpacity: 0.9 })
                .bindPopup(`<strong>⚓ ${escapeHTML(p.name)}</strong><br>Landmark: ${escapeHTML(p.landmark)}<br>Active craft: ${p.vessels_active}`);
        } else if (layerType === "thermal_front") {
            const coords = feature.geometry.coordinates.map(([lon, lat]) => [lat, lon]);
            layer = L.polyline(coords, { color: "#00f5d4", weight: 4, dashArray: "6, 8" })
                .bindPopup(`<strong>🌡️ ${escapeHTML(p.name)}</strong><br>||∇SST||: ${p.gradient} °C/km`);
        } else if (layerType === "eddy_core") {
            const [lon, lat] = feature.geometry.coordinates;
            const eddyColor = String(p.polarity || "").includes("Cyclonic") ? "#38bdf8" : "#f59e0b";
            layer = L.circleMarker([lat, lon], { radius: 9, color: eddyColor, fillColor: eddyColor, weight: 2, dashArray: "3, 3", fillOpacity: 0.28 })
                .bindPopup(`<strong>🌀 ${escapeHTML(p.name)}</strong><br>Okubo-Weiss W: ${p.okubo_weiss}×10⁻¹⁰ s⁻²<br>Vorticity: ${p.vorticity}×10⁻⁵ s⁻¹ | SLA: ${p.sla_m}m`);
        } else if (layerType === "chlorophyll_plume") {
            const coords = feature.geometry.coordinates[0].map(([lon, lat]) => [lat, lon]);
            layer = L.polygon(coords, { color: "#10b981", fillColor: "#10b981", weight: 1.5, fillOpacity: 0.25 })
                .bindPopup(`<strong>🌿 ${escapeHTML(p.name)}</strong><br>Mean Chl-a: ${p.mean_chl} mg/m³`);
        } else if (layerType === "pfz_zone") {
            const t = getI18n();
            const coords = feature.geometry.coordinates[0].map(([lon, lat]) => [lat, lon]);
            const color = p.safety === "SAFE" ? "#fbbf24" : p.safety === "CAUTION" ? "#f97316" : "#ef4444";
            const statusText = (t.verdict && t.verdict[p.safety]) || p.safety;
            const speciesLoc = translateSpecies(p.species);
            layer = L.polygon(coords, { color, fillColor: color, weight: 2, fillOpacity: 0.35 })
                .bindPopup(`<strong>🐟 ${escapeHTML(p.name)}</strong><br>${escapeHTML(t.popupStatus || "Status")}: ${escapeHTML(statusText)}<br>${escapeHTML(t.popupBearing || "Bearing")}: ${escapeHTML(p.bearing)} (${p.distance_km} km)<br>${escapeHTML(t.popupSpecies || "Species")}: ${escapeHTML(speciesLoc)}`);
        } else if (layerType === "safe_route") {
            const coords = feature.geometry.coordinates.map(([lon, lat]) => [lat, lon]);
            layer = L.polyline(coords, { color: "#ffffff", weight: 4, opacity: 0.95 })
                .bindPopup(`<strong>🧭 ${escapeHTML(p.name)}</strong><br>Distance: ${p.distance_km} km | Bearing: ${escapeHTML(p.bearing)}`);
        } else if (layerType === "hazard_zone") {
            const coords = feature.geometry.coordinates[0].map(([lon, lat]) => [lat, lon]);
            layer = L.polygon(coords, { color: "#ef4444", fillColor: "#ef4444", weight: 2, dashArray: "4, 6", fillOpacity: 0.35 })
                .bindPopup(`<strong>⚠️ ${escapeHTML(p.name)}</strong><br>Hs: ${p.wave_height_m}m | Wind: ${p.wind_speed_knots} kt`);
        } else if (layerType === "mpa") {
            const coords = feature.geometry.coordinates[0].map(([lon, lat]) => [lat, lon]);
            layer = L.polygon(coords, { color: "#a855f7", fillColor: "#a855f7", weight: 2, dashArray: "3, 6", fillOpacity: 0.2 })
                .bindPopup(`<strong>🛡️ ${escapeHTML(p.name)}</strong><br>${escapeHTML(p.regulation)}`);
        } else if (layerType === "imbl") {
            const coords = feature.geometry.coordinates.map(([lon, lat]) => [lat, lon]);
            layer = L.polyline(coords, { color: "#f43f5e", weight: 3, dashArray: "8, 6" })
                .bindPopup(`<strong>🚨 ${escapeHTML(p.name)}</strong><br>${escapeHTML(p.regulation)}`);
        }
        if (layer) targetGroup.addLayer(layer);
    });
}

async function submitQuery(queryText) {
    addUserMessage(queryText);
    const trail = document.getElementById("trailContent");
    trail.replaceChildren();
    const loadingStep = document.createElement("div");
    loadingStep.className = "trace-step";
    loadingStep.textContent = `Supervisor: Planning DAG for "${queryText}"...`;
    trail.appendChild(loadingStep);

    try {
        const res = await fetch(`${API_BASE}/api/query`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                query: queryText,
                session_id: currentSessionId,
                persona: currentPersona,
                vessel_class: currentVesselClass,
                language: currentLanguage,
                target_region: currentRegion,
            }),
        });
        if (!res.ok) throw new Error("API failed");
        const data = await res.json();
        currentSessionId = data.session_id;
        localStorage.setItem("orca_session_id", currentSessionId);
        handleAgentResponse(data);
        cacheTripBundle(data);
    } catch {
        addSystemMessage("⚠️ Unable to reach ORCA backend. Showing cached offline data if available.");
        loadCachedTripBundle();
    }
}

function handleAgentResponse(data) {
    const trail = document.getElementById("trailContent");
    trail.replaceChildren();
    (data.agent_trace || []).forEach((step) => {
        const div = document.createElement("div");
        div.className = "trace-step";
        const agentSpan = document.createElement("span");
        agentSpan.className = "trace-agent";
        agentSpan.textContent = `[${step.agent}]`;
        const descSpan = document.createElement("span");
        descSpan.className = "trace-desc";
        descSpan.textContent = step.thought;
        div.append(agentSpan, " ", descSpan);
        trail.appendChild(div);
    });

    latestDetectedLang = data.detected_language || "en";
    latestVoiceText = data.voice_transcript || data.advisory_text;
    const textToShow = (latestDetectedLang !== "en" && data.vernacular_text) ? data.vernacular_text : data.advisory_text;

    if (currentLanguage === "auto") applyUILanguage();
    addAssistantMessage(textToShow, latestVoiceText, latestDetectedLang, data.official_disclaimer);
    applyOceanState(data);
}

function safeRenderFormattedText(container, rawText) {
    const lines = String(rawText || "").split("\n");
    const frag = document.createDocumentFragment();
    lines.forEach((line, idx) => {
        const p = document.createElement("div");
        const parts = line.split(/(\*\*.*?\*\*)/g);
        parts.forEach((part) => {
            if (part.startsWith("**") && part.endsWith("**")) {
                const strong = document.createElement("strong");
                strong.textContent = part.slice(2, -2);
                p.appendChild(strong);
            } else {
                p.appendChild(document.createTextNode(part));
            }
        });
        frag.appendChild(p);
    });
    container.replaceChildren(frag);
}

function addUserMessage(text) {
    const chat = document.getElementById("chatMessages");
    const msg = document.createElement("div");
    msg.className = "chat-message user";

    const sender = document.createElement("div");
    sender.className = "message-sender";
    const strong = document.createElement("strong");
    strong.textContent = `You (${currentPersona})`;
    const ts = document.createElement("span");
    ts.className = "timestamp";
    ts.textContent = getCurrentTime();
    sender.append(strong, ts);

    const content = document.createElement("div");
    content.className = "message-content";
    content.textContent = text;
    msg.append(sender, content);
    chat.appendChild(msg);
    chat.scrollTop = chat.scrollHeight;
}

function addAssistantMessage(text, voiceText, langCode, disclaimer) {
    const chat = document.getElementById("chatMessages");
    const msg = document.createElement("div");
    msg.className = "chat-message assistant";

    const sender = document.createElement("div");
    sender.className = "message-sender";
    const strong = document.createElement("strong");
    strong.textContent = `ORCA Advisory (${langCode.toUpperCase()})`;
    const ts = document.createElement("span");
    ts.className = "timestamp";
    ts.textContent = getCurrentTime();
    sender.append(strong, ts);

    const content = document.createElement("div");
    content.className = "message-content";
    const bodyBox = document.createElement("div");
    safeRenderFormattedText(bodyBox, text);
    content.appendChild(bodyBox);

    if (voiceText) {
        const audioBtn = document.createElement("button");
        audioBtn.type = "button";
        audioBtn.className = "audio-play-btn";
        audioBtn.textContent = getI18n().listenBtn || "🔊 Listen to Voice Advisory";
        audioBtn.addEventListener("click", () => playVoiceAdvisory(voiceText, langCode));
        content.appendChild(audioBtn);
    }

    if (disclaimer) {
        const disc = document.createElement("div");
        disc.className = "disclaimer-note";
        disc.textContent = disclaimer;
        content.appendChild(disc);
    }

    msg.append(sender, content);
    chat.appendChild(msg);
    chat.scrollTop = chat.scrollHeight;
}

function addSystemMessage(text) {
    const chat = document.getElementById("chatMessages");
    const msg = document.createElement("div");
    msg.className = "chat-message assistant";
    msg.style.borderLeft = "3px solid var(--primary-cyan)";
    const content = document.createElement("div");
    content.className = "message-content";
    content.style.fontSize = "0.8rem";
    content.style.color = "var(--text-muted)";
    content.textContent = text;
    msg.appendChild(content);
    chat.appendChild(msg);
    chat.scrollTop = chat.scrollHeight;
}

function playVoiceAdvisory(text, langCode) {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text.replace(/\*\*/g, "").replace(/###/g, ""));
    utterance.lang = getSpeechLangCode(langCode || "en");
    utterance.rate = 0.95;
    window.speechSynthesis.speak(utterance);
}

function getSpeechLangCode(lang) {
    const map = { ta: "ta-IN", te: "te-IN", ml: "ml-IN", hi: "hi-IN", gu: "gu-IN", mr: "mr-IN", kn: "kn-IN", or: "or-IN", bn: "bn-IN" };
    return map[lang] || "en-IN";
}

function toggleGpsWatchdog() {
    const btn = document.getElementById("gpsWatchBtn");
    const statusBox = document.getElementById("cockpitGpsStatus");
    if (gpsWatchId !== null) {
        navigator.geolocation.clearWatch(gpsWatchId);
        gpsWatchId = null;
        btn.textContent = getI18n().gpsStart || "📍 Start GPS Geofence";
        statusBox.classList.remove("alarm");
        statusBox.textContent = "GPS Geofence Watchdog paused.";
        return;
    }
    if (!("geolocation" in navigator)) {
        statusBox.textContent = "GPS not supported on this device.";
        return;
    }
    btn.textContent = getI18n().gpsStop || "⏹ Stop GPS Watch";
    gpsWatchId = navigator.geolocation.watchPosition(
        (pos) => checkOfflineGeofence(pos.coords.longitude, pos.coords.latitude),
        () => { statusBox.textContent = "Waiting for satellite GPS fix..."; },
        { enableHighAccuracy: true, maximumAge: 5000 }
    );
}

function checkOfflineGeofence(lon, lat) {
    const statusBox = document.getElementById("cockpitGpsStatus");
    if (!latestGeoJSON) {
        statusBox.textContent = `GPS: ${lat.toFixed(4)}°N, ${lon.toFixed(4)}°E (No cached boundaries)`;
        return;
    }
    let minImblKm = Infinity;
    let insideMpa = false;

    for (const feat of latestGeoJSON.features || []) {
        if (feat.properties.layer === "imbl") {
            const coords = feat.geometry.coordinates || [];
            for (let i = 0; i < coords.length - 1; i++) {
                minImblKm = Math.min(minImblKm, pointToSegmentKm(lon, lat, coords[i], coords[i + 1]));
            }
            if (coords.length === 1) {
                minImblKm = Math.min(minImblKm, haversineKm(lon, lat, coords[0][0], coords[0][1]));
            }
        } else if (feat.properties.layer === "mpa") {
            const ring = feat.geometry.coordinates[0];
            if (pointInRing(lon, lat, ring)) insideMpa = true;
        }
    }

    const t = getI18n();
    const uiLang = getActiveUiLang();
    if (insideMpa || minImblKm <= 5.556) {
        statusBox.classList.add("alarm");
        const alarmMsg = insideMpa
            ? (t.gpsMpaAlarm || "Inside Restricted MPA! Alter course outward.")
            : (t.gpsImblAlarm || `Within ${(minImblKm / 1.852).toFixed(1)} nm of IMBL border! Turn shoreward.`);
        statusBox.textContent = `🚨 ${alarmMsg}`;
        playVoiceAdvisory(alarmMsg, uiLang);
    } else {
        statusBox.classList.remove("alarm");
        statusBox.textContent = `${t.gpsClear || "✅ GPS Clear"} (${lat.toFixed(3)}°N, ${lon.toFixed(3)}°E)`;
    }
}

function pointToSegmentKm(lon, lat, a, b) {
    const midLatRad = ((lat + a[1] + b[1]) / 3) * (Math.PI / 180);
    const kx = 111.32 * Math.cos(midLatRad);
    const ky = 110.574;
    const ax = (a[0] - lon) * kx, ay = (a[1] - lat) * ky;
    const bx = (b[0] - lon) * kx, by = (b[1] - lat) * ky;
    const dx = bx - ax, dy = by - ay;
    const lenSq = dx * dx + dy * dy;
    if (lenSq === 0) return Math.hypot(ax, ay);
    const t = Math.max(0, Math.min(1, -(ax * dx + ay * dy) / lenSq));
    return Math.hypot(ax + t * dx, ay + t * dy);
}

function haversineKm(lon1, lat1, lon2, lat2) {
    const toRad = (d) => (d * Math.PI) / 180;
    const dLat = toRad(lat2 - lat1);
    const dLon = toRad(lon2 - lon1);
    const a = Math.sin(dLat / 2) ** 2 + Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
    return 6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function pointInRing(x, y, ring) {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
        const [xi, yi] = ring[i];
        const [xj, yj] = ring[j];
        if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
}

function renderCharts() {
    if (typeof Chart === "undefined" || !latestForecastSeries) return;
    const labels = (latestForecastSeries.time || []).slice(0, 48).map((t) => String(t).slice(5, 16).replace("T", " "));

    Object.values(chartInstances).forEach((c) => c.destroy());

    const darkLegend = { labels: { color: "#e2e8f0", font: { size: 11 } } };
    const darkAxis = { ticks: { color: "#94a3b8", maxTicksLimit: 8 }, grid: { color: "rgba(255,255,255,0.08)" } };

    chartInstances.waveWind = new Chart(document.getElementById("waveWindChart"), {
        type: "line",
        data: {
            labels,
            datasets: [
                { label: "Wave Hs (m)", data: (latestForecastSeries.wave_height_m || []).slice(0, 48), borderColor: "#00f5d4", tension: 0.3 },
                { label: "Wind Gusts (kt)", data: (latestForecastSeries.wind_gusts_knots || []).slice(0, 48), borderColor: "#f59e0b", yAxisID: "y1", tension: 0.3 },
            ],
        },
        options: {
            responsive: true,
            plugins: { legend: darkLegend },
            scales: {
                x: darkAxis,
                y: { position: "left", ...darkAxis },
                y1: { position: "right", ticks: { color: "#f59e0b" }, grid: { drawOnChartArea: false } },
            },
        },
    });

    const tideDatasets = [
        { label: "Total Sea Level / Tide+Surge (m MSL)", data: (latestForecastSeries.sea_level_height_msl || []).slice(0, 48), borderColor: "#3b82f6", fill: true, backgroundColor: "rgba(59,130,246,0.18)", tension: 0.35 },
    ];
    if (latestForecastSeries.harmonic_tide_m && latestForecastSeries.harmonic_tide_m.length) {
        tideDatasets.push({
            label: `Harmonic Tide (${latestTideModel} / pyTMD)`,
            data: latestForecastSeries.harmonic_tide_m.slice(0, 48),
            borderColor: "#00f5d4",
            borderDash: [5, 4],
            tension: 0.35,
        });
    }

    chartInstances.tide = new Chart(document.getElementById("tideChart"), {
        type: "line",
        data: { labels, datasets: tideDatasets },
        options: { responsive: true, plugins: { legend: darkLegend }, scales: { x: darkAxis, y: darkAxis } },
    });

    if (latestDiagnostics && latestDiagnostics.comparison_series) {
        const cs = latestDiagnostics.comparison_series;
        chartInstances.anomaly = new Chart(document.getElementById("anomalyChart"), {
            type: "bar",
            data: {
                labels: cs.labels,
                datasets: [
                    { label: "Historical Chl-a Baseline (mg/m³)", data: cs.baseline_chl_mg_m3, backgroundColor: "rgba(16, 185, 129, 0.55)" },
                    { label: "Observed Current Chl-a", data: cs.labels.map((_, i) => (i === cs.labels.length - 1 ? cs.current_chl_point : null)), backgroundColor: "#fbbf24" },
                ],
            },
            options: { responsive: true, plugins: { legend: darkLegend }, scales: { x: darkAxis, y: darkAxis } },
        });
    }
}

async function runScenarioSimulation() {
    const scenarioType = document.getElementById("scenarioTypeSelect").value;
    const delta = parseFloat(document.getElementById("deltaRange").value);
    const resultBox = document.getElementById("simulationResultBox");
    resultBox.classList.remove("hidden");
    resultBox.textContent = `Running live perturbation (${scenarioType}, +${delta}°C)...`;

    try {
        const res = await fetch(`${API_BASE}/api/simulate`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                scenario_type: scenarioType,
                intensity_delta: delta,
                target_region: currentRegion,
                vessel_class: currentVesselClass,
            }),
        });
        const sim = await res.json();
        const imp = sim.simulation_impact;
        resultBox.textContent = `Status: ${imp.go_nogo_status} | SST Shift: ${imp.mean_sst_shift} | Safe PFZs: ${imp.safe_pfz_count} | Wave: ${imp.wave_hs_m} | Route: ${imp.safe_route_km} km`;
        if (sim.updated_geojson) renderGeoJSONLayers(sim.updated_geojson);
    } catch {
        resultBox.textContent = "Simulation request failed.";
    }
}

async function loadKnowledgeGraph() {
    const container = document.getElementById("kgGraphContainer");
    container.textContent = "Loading Marine S-GMKG nodes...";
    try {
        const res = await fetch(`${API_BASE}/api/kg/graph`);
        const kg = await res.json();
        container.replaceChildren();
        kg.nodes.forEach((node) => {
            const chip = document.createElement("div");
            chip.className = "kg-node-chip " + (node.type === "Functional_Operator" ? "kg-node-op" : node.type === "Derived_Data" ? "kg-node-derived" : "kg-node-io");
            const title = document.createElement("strong");
            title.textContent = node.label;
            const desc = document.createElement("div");
            desc.style.fontSize = "0.65rem";
            desc.style.color = "#94a3b8";
            desc.textContent = node.desc;
            chip.append(title, desc);
            container.appendChild(chip);
        });
    } catch {
        container.textContent = "Failed to load Knowledge Graph.";
    }
}

function exportGeoJSON() {
    if (!latestGeoJSON) return;
    const blob = new Blob([JSON.stringify(latestGeoJSON, null, 2)], { type: "application/geo+json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `orca_${currentRegion}_${currentVesselClass}.geojson`;
    a.click();
    URL.revokeObjectURL(url);
}

function getCurrentTime() {
    return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function escapeHTML(str) {
    return String(str).replace(/[&<>'"]/g, (t) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" }[t] || t));
}
