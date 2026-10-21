// ORCA-Agents Interactive Geospatial Client
// Multi-Agent Conversational Platform for Evidence-Based Marine Ecosystem Advisory

const API_BASE = window.location.origin.includes(":8000") ? "" : "http://127.0.0.1:8000";

let map;
let layerGroups = {
    thermal_front: L.featureGroup(),
    chlorophyll_plume: L.featureGroup(),
    pfz_zone: L.featureGroup(),
    hazard_zone: L.featureGroup(),
    harbor: L.featureGroup(),
    mpa: L.featureGroup()
};

let currentRegion = "bay_of_bengal";
let currentPersona = "fisherman";
let currentLanguage = "en";

// Region coordinate centers [lat, lon]
const REGION_CENTERS = {
    "bay_of_bengal": [17.5, 83.5, 8],
    "arabian_sea": [12.5, 74.0, 7],
    "palk_bay": [9.3, 79.4, 9]
};

// Initialize Application
document.addEventListener("DOMContentLoaded", () => {
    initMap();
    initEventListeners();
    loadInitialLayers();
});

// 1. Map Initialization
function initMap() {
    const center = REGION_CENTERS[currentRegion];
    map = L.map("map", {
        center: [center[0], center[1]],
        zoom: center[2],
        zoomControl: false
    });

    L.control.zoom({ position: "topright" }).addTo(map);

    // CartoDB Dark Matter Basemap (Clean, high-contrast dark ocean)
    L.tileLayer("https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png", {
        attribution: '&copy; <a href="https://carto.com/">CARTO</a>, ISRO MOSDAC, INCOIS',
        subdomains: "abcd",
        maxZoom: 19
    }).addTo(map);

    // Add all feature groups to map
    Object.values(layerGroups).forEach(group => group.addTo(map));
}

// 2. Event Listeners Setup
function initEventListeners() {
    // Header Selectors
    document.getElementById("regionSelect").addEventListener("change", (e) => {
        currentRegion = e.target.value;
        const [lat, lon, zoom] = REGION_CENTERS[currentRegion];
        map.flyTo([lat, lon], zoom, { duration: 1.5 });
        loadInitialLayers();
    });

    document.getElementById("personaSelect").addEventListener("change", (e) => {
        currentPersona = e.target.value;
        addSystemMessage(`Switched persona to: <strong>${e.target.options[e.target.selectedIndex].text}</strong>. Future queries will adapt navigational and safety framing.`);
    });

    document.getElementById("languageSelect").addEventListener("change", (e) => {
        currentLanguage = e.target.value;
    });

    // Layer Checkbox Toggles
    const toggleMap = {
        "layerThermalFronts": "thermal_front",
        "layerChlorophyll": "chlorophyll_plume",
        "layerPFZ": "pfz_zone",
        "layerHazards": "hazard_zone",
        "layerHarbors": ["harbor", "mpa"]
    };

    Object.entries(toggleMap).forEach(([checkboxId, layerKey]) => {
        document.getElementById(checkboxId).addEventListener("change", (e) => {
            const isChecked = e.target.checked;
            if (Array.isArray(layerKey)) {
                layerKey.forEach(k => isChecked ? map.addLayer(layerGroups[k]) : map.removeLayer(layerGroups[k]));
            } else {
                isChecked ? map.addLayer(layerGroups[layerKey]) : map.removeLayer(layerGroups[layerKey]);
            }
        });
    });

    // Quick Prompt Chips
    document.querySelectorAll(".chip-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const query = btn.getAttribute("data-query");
            document.getElementById("userInput").value = query;
            submitQuery(query);
        });
    });

    // Chat Form Submit
    document.getElementById("chatForm").addEventListener("submit", (e) => {
        e.preventDefault();
        const input = document.getElementById("userInput");
        const query = input.value.trim();
        if (!query) return;
        submitQuery(query);
        input.value = "";
    });

    // Clear Chat
    document.getElementById("clearChatBtn").addEventListener("click", () => {
        document.getElementById("chatMessages").innerHTML = "";
        addSystemMessage("Chat reset. Ready for new oceanographic queries.");
    });

    // Collapsible Reasoning Trail
    document.getElementById("toggleTrailBtn").addEventListener("click", () => {
        const content = document.getElementById("trailContent");
        const icon = document.getElementById("trailToggleIcon");
        content.classList.toggle("open");
        icon.textContent = content.classList.contains("open") ? "▼" : "▲";
    });

    // Modals
    const scenarioModal = document.getElementById("scenarioModal");
    const kgModal = document.getElementById("kgModal");

    document.getElementById("scenarioBtn").addEventListener("click", () => scenarioModal.classList.remove("hidden"));
    document.getElementById("closeScenarioModal").addEventListener("click", () => scenarioModal.classList.add("hidden"));

    document.getElementById("kgBtn").addEventListener("click", () => {
        kgModal.classList.remove("hidden");
        loadKnowledgeGraph();
    });
    document.getElementById("closeKgModal").addEventListener("click", () => kgModal.classList.add("hidden"));

    // Scenario Delta Slider
    const deltaRange = document.getElementById("deltaRange");
    const deltaDisplay = document.getElementById("deltaValueDisplay");
    deltaRange.addEventListener("input", (e) => {
        deltaDisplay.textContent = `+${parseFloat(e.target.value).toFixed(1)} °C`;
    });

    document.getElementById("runSimulationBtn").addEventListener("click", runScenarioSimulation);

    // Voice Input Button (Web Speech Recognition)
    const voiceBtn = document.getElementById("voiceInputBtn");
    if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        const recognition = new SpeechRecognition();
        recognition.continuous = false;
        recognition.interimResults = false;

        voiceBtn.addEventListener("click", () => {
            recognition.lang = getSpeechLangCode(currentLanguage);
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
}

// 3. Data Loading & Layer Rendering
async function loadInitialLayers() {
    try {
        const res = await fetch(`${API_BASE}/api/layers?region=${currentRegion}`);
        const geojson = await res.json();
        renderGeoJSONLayers(geojson);
    } catch (err) {
        console.error("Failed to fetch initial layers:", err);
    }
}

function renderGeoJSONLayers(geojson) {
    // Clear existing features in all groups
    Object.values(layerGroups).forEach(group => group.clearLayers());

    geojson.features.forEach(feature => {
        const layerType = feature.properties.layer;
        const targetGroup = layerGroups[layerType];
        if (!targetGroup) return;

        let leafletLayer;

        if (layerType === "harbor") {
            // Anchor / Lighthouse Marker
            const [lon, lat] = feature.geometry.coordinates;
            leafletLayer = L.circleMarker([lat, lon], {
                radius: 8,
                fillColor: "#3b82f6",
                color: "#fff",
                weight: 2,
                opacity: 1,
                fillOpacity: 0.9
            }).bindPopup(`
                <div style="color: #000; font-family: sans-serif;">
                    <h4 style="margin-bottom: 4px;">⚓ ${feature.properties.name}</h4>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>State:</strong> ${feature.properties.state}</p>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Landmark:</strong> ${feature.properties.landmark}</p>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Active Craft:</strong> ${feature.properties.vessels_active}</p>
                </div>
            `);
        } else if (layerType === "thermal_front") {
            // Cyan dashed thermal front gradient line
            const coords = feature.geometry.coordinates.map(([lon, lat]) => [lat, lon]);
            leafletLayer = L.polyline(coords, {
                color: "#00f5d4",
                weight: 4,
                dashArray: "6, 8",
                opacity: 0.95
            }).bindPopup(`
                <div style="color: #000; font-family: sans-serif;">
                    <h4 style="color: #008b7d;">🌡️ ${feature.properties.name}</h4>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Horizontal Gradient:</strong> ${feature.properties.gradient} °C/km</p>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>SST Core:</strong> ${feature.properties.sst_core} °C</p>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Upwelling:</strong> ${feature.properties.upwelling}</p>
                </div>
            `);
        } else if (layerType === "chlorophyll_plume") {
            // Emerald green translucent bloom polygon
            const coords = feature.geometry.coordinates[0].map(([lon, lat]) => [lat, lon]);
            leafletLayer = L.polygon(coords, {
                color: "#10b981",
                fillColor: "#10b981",
                weight: 1.5,
                fillOpacity: 0.25
            }).bindPopup(`
                <div style="color: #000; font-family: sans-serif;">
                    <h4 style="color: #059669;">🌿 ${feature.properties.name}</h4>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Mean Chl-a:</strong> ${feature.properties.mean_chl} mg/m³</p>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Phytoplankton:</strong> ${feature.properties.density}</p>
                </div>
            `);
        } else if (layerType === "pfz_zone") {
            // Gold polygon with pulse styling
            const coords = feature.geometry.coordinates[0].map(([lon, lat]) => [lat, lon]);
            const isSafe = feature.properties.safety === "SAFE";
            leafletLayer = L.polygon(coords, {
                color: isSafe ? "#fbbf24" : "#ef4444",
                fillColor: isSafe ? "#fbbf24" : "#ef4444",
                weight: 2,
                fillOpacity: 0.35
            }).bindPopup(`
                <div style="color: #000; font-family: sans-serif;">
                    <h4 style="color: #b45309;">🐟 ${feature.properties.name}</h4>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Status:</strong> <span style="font-weight: bold; color: ${isSafe ? 'green' : 'red'};">${feature.properties.safety}</span></p>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Target Species:</strong> ${feature.properties.species}</p>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Bearing:</strong> ${feature.properties.bearing} (${feature.properties.distance_km} km)</p>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Depth Margin:</strong> ${feature.properties.depth}</p>
                </div>
            `);
        } else if (layerType === "hazard_zone") {
            // Red warning hatch zone
            const coords = feature.geometry.coordinates[0].map(([lon, lat]) => [lat, lon]);
            leafletLayer = L.polygon(coords, {
                color: "#ef4444",
                fillColor: "#ef4444",
                weight: 2,
                dashArray: "4, 6",
                fillOpacity: 0.35
            }).bindPopup(`
                <div style="color: #000; font-family: sans-serif;">
                    <h4 style="color: #b91c1c;">⚠️ ${feature.properties.name}</h4>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Significant Wave Height:</strong> ${feature.properties.wave_height_m} m</p>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Wind Speed:</strong> ${feature.properties.wind_speed_knots} knots</p>
                    <p style="font-size: 12px; margin: 2px 0; font-weight: bold; color: red;">DANGER: Small craft avoid</p>
                </div>
            `);
        } else if (layerType === "mpa") {
            // Purple protected polygon
            const coords = feature.geometry.coordinates[0].map(([lon, lat]) => [lat, lon]);
            leafletLayer = L.polygon(coords, {
                color: "#a855f7",
                fillColor: "#a855f7",
                weight: 2,
                dashArray: "3, 6",
                fillOpacity: 0.2
            }).bindPopup(`
                <div style="color: #000; font-family: sans-serif;">
                    <h4 style="color: #7e22ce;">🛡️ ${feature.properties.name}</h4>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Classification:</strong> ${feature.properties.type}</p>
                    <p style="font-size: 12px; margin: 2px 0;"><strong>Regulation:</strong> ${feature.properties.regulation}</p>
                </div>
            `);
        }

        if (leafletLayer) {
            targetGroup.addLayer(leafletLayer);
        }
    });
}

// 4. Query Submission & Agent Trace Rendering
async function submitQuery(queryText) {
    addUserMessage(queryText);

    // Show loading state in trail
    const trail = document.getElementById("trailContent");
    trail.innerHTML = `
        <div class="trace-step">
            <span class="trace-agent">Supervisor</span>
            <span class="trace-desc">Decomposing query: "${queryText}" into Task DAG...</span>
        </div>
    `;

    try {
        const payload = {
            query: queryText,
            persona: currentPersona,
            language: currentLanguage,
            target_region: currentRegion
        };

        const res = await fetch(`${API_BASE}/api/query`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });

        if (!res.ok) throw new Error("API call failed");

        const data = await res.json();
        handleAgentResponse(data);
    } catch (err) {
        addAssistantMessage("⚠️ Error: Unable to communicate with ORCA multi-agent engine. Ensure backend is running.");
        console.error("Query Error:", err);
    }
}

function handleAgentResponse(data) {
    // 1. Render ReAct Thought Trace
    const trail = document.getElementById("trailContent");
    trail.innerHTML = "";
    data.agent_trace.forEach(step => {
        const div = document.createElement("div");
        div.className = "trace-step";
        div.innerHTML = `<span class="trace-agent">[${step.agent}]</span> <span class="trace-desc">${step.thought}</span>`;
        trail.appendChild(div);
    });

    // 2. Render Response Message
    const textToShow = (currentLanguage !== "en" && data.vernacular_text) 
        ? data.vernacular_text 
        : data.advisory_text;

    addAssistantMessage(textToShow, data.voice_transcript, data.key_metrics);

    // 3. Update Realtime Metric Chips
    if (data.key_metrics) {
        document.getElementById("metricSST").textContent = data.key_metrics.sst_core_temp || "28.4 °C";
        document.getElementById("metricConf").textContent = data.key_metrics.model_confidence || "94.2%";
    }

    // 4. Update Map with new Spatial Data
    if (data.spatial_data) {
        renderGeoJSONLayers(data.spatial_data);
    }
}

// 5. Chat UI Helpers
function addUserMessage(text) {
    const chat = document.getElementById("chatMessages");
    const msg = document.createElement("div");
    msg.className = "chat-message user";
    msg.innerHTML = `
        <div class="message-sender">
            <strong>You (${currentPersona})</strong>
            <span class="timestamp">${getCurrentTime()}</span>
        </div>
        <div class="message-content">${escapeHTML(text)}</div>
    `;
    chat.appendChild(msg);
    chat.scrollTop = chat.scrollHeight;
}

function addAssistantMessage(text, voiceText, metrics) {
    const chat = document.getElementById("chatMessages");
    const msg = document.createElement("div");
    msg.className = "chat-message assistant";

    let formattedText = formatMarkdown(text);

    let audioBtnHtml = "";
    if (voiceText) {
        audioBtnHtml = `
            <button class="audio-play-btn" onclick="playVoiceAdvisory(\`${encodeURIComponent(voiceText)}\`)">
                🔊 Listen to Voice Advisory
            </button>
        `;
    }

    msg.innerHTML = `
        <div class="message-sender">
            <span class="agent-avatar">🌊</span>
            <strong>ORCA Marine Advisory</strong>
            <span class="timestamp">${getCurrentTime()}</span>
        </div>
        <div class="message-content">
            ${formattedText}
            ${audioBtnHtml}
        </div>
    `;
    chat.appendChild(msg);
    chat.scrollTop = chat.scrollHeight;
}

function addSystemMessage(text) {
    const chat = document.getElementById("chatMessages");
    const msg = document.createElement("div");
    msg.className = "chat-message assistant";
    msg.style.borderLeft = "3px solid var(--primary-cyan)";
    msg.innerHTML = `<div class="message-content" style="font-size: 0.8rem; color: var(--text-muted);">${text}</div>`;
    chat.appendChild(msg);
    chat.scrollTop = chat.scrollHeight;
}

// 6. Voice Advisory (Web Speech API)
function playVoiceAdvisory(encodedText) {
    const text = decodeURIComponent(encodedText);
    if (!('speechSynthesis' in window)) {
        alert("Speech synthesis is not supported on this browser.");
        return;
    }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = getSpeechLangCode(currentLanguage);
    utterance.rate = 0.95;
    window.speechSynthesis.speak(utterance);
}

function getSpeechLangCode(lang) {
    switch(lang) {
        case "ta": return "ta-IN";
        case "te": return "te-IN";
        case "ml": return "ml-IN";
        case "hi": return "hi-IN";
        default: return "en-IN";
    }
}

// 7. Scenario Simulation Handler
async function runScenarioSimulation() {
    const scenarioType = document.getElementById("scenarioTypeSelect").value;
    const delta = parseFloat(document.getElementById("deltaRange").value);
    const resultBox = document.getElementById("simulationResultBox");

    resultBox.classList.remove("hidden");
    resultBox.innerHTML = `<em>Running hydrodynamic perturbation model for ${scenarioType} (+${delta}°C)...</em>`;

    try {
        const res = await fetch(`${API_BASE}/api/simulate`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                scenario_type: scenarioType,
                intensity_delta: delta,
                target_region: currentRegion
            })
        });

        const sim = await res.json();
        resultBox.innerHTML = `
            <h4 style="color: var(--primary-cyan); margin-bottom: 6px;">Simulation Outcome:</h4>
            <p><strong>SST Shift:</strong> ${sim.simulation_impact.mean_sst_shift}</p>
            <p><strong>Front Displacement:</strong> ${sim.simulation_impact.thermal_front_displacement}</p>
            <p><strong>Pelagic Response:</strong> ${sim.simulation_impact.pelagic_species_response}</p>
            <p><strong>Upwelling Effect:</strong> ${sim.simulation_impact.coastal_upwelling_effect}</p>
        `;

        if (sim.updated_geojson) {
            renderGeoJSONLayers(sim.updated_geojson);
        }
    } catch (err) {
        resultBox.innerHTML = `<span style="color: red;">Simulation calculation failed.</span>`;
    }
}

// 8. Knowledge Graph Explorer Viewer
async function loadKnowledgeGraph() {
    const container = document.getElementById("kgGraphContainer");
    container.innerHTML = "<em>Retrieving Marine S-GMKG ontology triples...</em>";

    try {
        const res = await fetch(`${API_BASE}/api/kg/graph`);
        const kg = await res.json();
        container.innerHTML = "";

        kg.nodes.forEach(node => {
            const chip = document.createElement("div");
            let typeClass = "kg-node-io";
            if (node.type === "Functional_Operator") typeClass = "kg-node-op";
            else if (node.type === "Derived_Data") typeClass = "kg-node-derived";

            chip.className = `kg-node-chip ${typeClass}`;
            chip.innerHTML = `
                <strong>${node.label}</strong>
                <div style="font-size: 0.65rem; color: #94a3b8; margin-top: 2px;">${node.desc}</div>
            `;
            container.appendChild(chip);
        });
    } catch (err) {
        container.innerHTML = "<span style='color: red;'>Failed to load Knowledge Graph.</span>";
    }
}

// Utilities
function getCurrentTime() {
    const d = new Date();
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function escapeHTML(str) {
    return str.replace(/[&<>'"]/g, tag => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        "'": '&#39;',
        '"': '&quot;'
    }[tag] || tag));
}

function formatMarkdown(text) {
    return text
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/### (.*?)\n/g, '<h4 style="margin: 6px 0; color: var(--primary-cyan);">$1</h4>')
        .replace(/- \*\*(.*?)\*\*/g, '• <strong>$1</strong>')
        .replace(/\n\n/g, '<br><br>')
        .replace(/\n/g, '<br>');
}
