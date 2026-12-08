// ORCA Ops Deck: immersive map-first mode — live sector strip, streamed agent conversation,
// sea-state instruments, a playable 72-hour forecast and a Ctrl+K command palette.
(function () {
    const { $, $$, el, api, apiStream, state, setState, toast, renderMarkdown, localVerdict, speak, store, escapeHTML } = ORCA;

    // Wave-height limits per vessel class (metres): [safe below, NO-GO from]. Mirrors marine_hazards.py.
    const LIMITS = { class_a: [1.25, 2.0], class_b: [2.0, 2.5], class_c: [2.5, 4.0] };
    const VESSEL_NAME = { class_a: "Class A · canoe / kattumaram", class_b: "Class B · motorised FRP", class_c: "Class C · mechanised trawler" };
    // Sector strip runs around the coast: west coast north→south, east coast south→north, then islands.
    const SECTORS = [
        ["gujarat_coast", "Gujarat"], ["konkan_karnataka", "Konkan"], ["arabian_sea", "Kerala"],
        ["palk_bay", "Palk Bay"], ["bay_of_bengal", "Vizag"], ["odisha_bengal", "Odisha"], ["andaman_islands", "Andaman"],
    ];
    const PROMPTS = {
        fisherman: ["Where is the nearest safe fishing zone today?", "Is it safe for my boat tomorrow morning?", "When is the next high tide?", "What are the wave limits for my boat?"],
        authority: ["Which zones should be avoided due to hazards or boundaries?", "Any cyclone or lightning alerts for this sector?", "Check sea state and fleet exposure for tomorrow evening", "Explain the port storm warning signals"],
        researcher: ["Analyse SST fronts, eddies and chlorophyll here", "Why has fish productivity declined in this region?", "What does the Okubo-Weiss parameter measure?", "Show the safest route avoiding IMBL and protected areas"],
    };
    const STEP_OF = { InputGuardrail: 0, SupervisorAgent: 0, DataRetrievalAgent: 1, SpatialAnalysisAgent: 2, KnowledgeRetrievalAgent: 3, PersonaAdvisoryAgent: 4, OutputSafetyRail: 5 };

    let map;
    let groups = {};
    let labels;
    let bases = {};
    let latest = null;
    let series = null;
    let scoreByName = {};
    let overview = {};
    let busy = false;
    let layerReq = 0;
    let layersInFlight = false;
    let playTimer = null;
    let hourTimer = null;
    let lastVoice = { text: "", lang: "en" };
    let paletteItems = [];
    let paletteSel = 0;

    // ------------------------------------------------------------------ init
    function init() {
        map = L.map("opsMap", { zoomControl: false, attributionControl: true, center: [17.7, 83.6], zoom: 8 });
        L.control.zoom({ position: "topright" }).addTo(map);
        const esri = (path, o = {}) => L.tileLayer(`https://server.arcgisonline.com/ArcGIS/rest/services/${path}/MapServer/tile/{z}/{y}/{x}`, { maxZoom: 16, ...o });
        bases.dark = esri("Canvas/World_Dark_Gray_Base", { attribution: "Esri, HERE, Garmin, © OpenStreetMap contributors" }).addTo(map);
        bases.ref = esri("Canvas/World_Dark_Gray_Reference", { opacity: 0.8 }).addTo(map);
        bases.sat = esri("World_Imagery", { attribution: "Esri, Maxar, Earthstar Geographics" });
        fetch("assets/india_coastline.geojson").then((r) => (r.ok ? r.json() : null)).then((g) => {
            if (g) L.geoJSON(g, { style: { color: "#38e1ff", weight: 0.8, opacity: 0.35, fillOpacity: 0 }, interactive: false }).addTo(map);
        }).catch(() => {});
        ["chlorophyll_plume", "thermal_front", "hazard_zone", "limits", "pfz_zone", "safe_route", "harbor"].forEach((k) => { groups[k] = L.featureGroup().addTo(map); });
        labels = L.layerGroup().addTo(map);

        buildSectorStrip();
        buildGaugeScaffold();
        buildCompassTicks();
        welcome();

        // Controls
        $$("#opsVessel button").forEach((b) => b.addEventListener("click", () => { setState({ vessel: b.dataset.vessel }); syncControls(); loadLayers(false); loadOverview(); }));
        $("#opsLang").addEventListener("change", (e) => setState({ language: e.target.value }));
        $$(".ops-persona button").forEach((b) => b.addEventListener("click", () => setPersona(b.dataset.persona)));
        $$("#opsLayers button").forEach((b) => b.addEventListener("click", () => toggleLayer(b)));
        $("#opsNewSession").addEventListener("click", () => { setState({ sessionId: null }); note("New conversation · context cleared"); });
        $("#opsForm").addEventListener("submit", (e) => { e.preventDefault(); const q = $("#opsInput").value.trim(); if (q) submit(q); });
        const input = $("#opsInput");
        input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#opsForm").requestSubmit(); } });
        input.addEventListener("input", () => { input.style.height = "auto"; input.style.height = `${Math.min(input.scrollHeight, 120)}px`; });
        $("#opsPlay").addEventListener("click", togglePlay);
        $("#opsHour").addEventListener("input", (e) => setHour(Number(e.target.value), true));
        $("#opsCmdBtn").addEventListener("click", openPalette);
        $("#opsPalette").addEventListener("click", (e) => { if (e.target.id === "opsPalette") closePalette(); });
        $("#opsPaletteInput").addEventListener("input", renderPalette);
        $("#opsPaletteInput").addEventListener("keydown", paletteKeys);
        $$("#opsTabs button").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));
        setTab("ask");
        initVoice();

        document.addEventListener("keydown", globalKeys);
        document.addEventListener("orca:state", (e) => { if ("language" in e.detail) $("#opsLang").value = state.language; });
        window.addEventListener("resize", () => drawChart());

        setPersona(state.persona, true);
        syncControls();
        loadHealth();
        loadOverview();
        setInterval(() => { $("#opsClock").textContent = ORCA.fmtTime(); }, 15000);
        $("#opsClock").textContent = ORCA.fmtTime();
    }

    function show(params) {
        const r = params && params.get("region");
        if (r && state.regions.some((x) => x.id === r) && r !== state.region) selectRegion(r);
        else if (!latest) loadLayers(true);
        syncControls();
        setTimeout(() => { map.invalidateSize(); drawChart(); }, 80);
    }

    function syncControls() {
        $$("#opsVessel button").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.vessel === state.vessel)));
        $("#opsLang").value = state.language;
        $$(".ops-sector").forEach((b) => b.setAttribute("aria-current", String(b.dataset.region === state.region)));
        const cur = $(`.ops-sector[data-region="${state.region}"]`);
        if (cur) cur.scrollIntoView({ block: "nearest", inline: "center", behavior: "smooth" });
    }

    function setTab(tab) {
        $("#view-ops").dataset.tab = tab;
        $$("#opsTabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
        if (tab === "time") setTimeout(drawChart, 30);
    }

    // ------------------------------------------------------------- sectors
    function buildSectorStrip() {
        const nav = $("#opsSectors");
        const known = new Set(state.regions.map((r) => r.id));
        const list = SECTORS.filter(([id]) => !known.size || known.has(id));
        nav.replaceChildren(...list.map(([id, name]) => el("button", {
            type: "button", class: "ops-sector", "data-region": id, title: ORCA.regionLabel(id),
            onclick: () => selectRegion(id),
        }, el("i", { class: "UNKNOWN" }), name, el("small", { text: "" }))));
    }

    function selectRegion(id) {
        if (id === state.region && latest) { flyHome(); return; }
        setState({ region: id });
        syncControls();
        loadLayers(true);
    }

    async function loadOverview() {
        try {
            const d = await api(`/api/overview?vessel_class=${state.vessel}`);
            overview = {};
            (d.sectors || []).forEach((s) => { overview[s.region] = s; });
            $$(".ops-sector").forEach((b) => {
                const s = overview[b.dataset.region];
                if (!s) return;
                b.querySelector("i").className = s.verdict || "UNKNOWN";
                b.querySelector("small").textContent = s.wave_hs_m !== undefined && s.wave_hs_m !== null ? `${Number(s.wave_hs_m).toFixed(1)}m` : "";
                b.title = `${s.label} · ${localVerdict(s.verdict)} · Hs ${s.wave_hs_m ?? "—"} m · wind ${s.wind_kt ?? "—"} kt`;
            });
        } catch { /* strip stays neutral */ }
    }

    async function loadHealth() {
        const dot = $("#opsFeedDot");
        try {
            const h = await api("/api/health");
            dot.className = "ops-pulse";
            dot.title = `Backend online · ${h.llm_enabled ? `LLM ${h.llm_model}` : "rulebook + RAG"} · KB ${h.kb_passages ?? "—"} passages`;
        } catch {
            dot.className = "ops-pulse down";
            dot.title = "Backend unreachable — showing saved data";
        }
    }

    // --------------------------------------------------------------- layers
    async function loadLayers(fit) {
        const req = ++layerReq;
        const hour = Number($("#opsHour").value);
        layersInFlight = true;
        if (fit) $("#opsHarbor").textContent = "Loading sector…";
        try {
            const d = await api(`/api/layers?region=${state.region}&vessel_class=${state.vessel}&hour_offset=${hour}`);
            if (req !== layerReq) return;
            if (d.pfzs) scoreByName = Object.fromEntries(d.pfzs.map((p) => [p.name, p]));
            if (d.forecast_series && d.forecast_series.time) series = d.forecast_series;
            apply(d, fit);
            store.set(`bundle_${state.region}`, { savedAt: Date.now(), data: latest });
        } catch (e) {
            if (req !== layerReq) return;
            const cached = store.get(`bundle_${state.region}`, null);
            if (cached) { apply(cached.data, fit); toast("Live data unavailable — showing the last saved copy for this sector."); }
            else toast(`Could not load sector: ${e.message}`);
        } finally {
            if (req === layerReq) layersInFlight = false;
        }
    }

    function apply(d, fit) {
        latest = {
            geojson: d.geojson || d.spatial_data, key_metrics: d.key_metrics || {}, tide_summary: d.tide_summary,
            safe_route: d.safe_route, alerts: d.alerts || [], provenance: d.provenance || [], forecast_series: series,
        };
        const bounds = ORCA.renderOceanLayers(groups, latest.geojson, "dark");
        renderPfzLabels();
        if (fit) {
            if (bounds.isValid()) map.flyToBounds(bounds.pad(0.3), { maxZoom: 9, duration: 1.1 });
            else flyHome();
        }
        renderInstruments();
        drawChart();
    }

    function flyHome() {
        const r = state.regions.find((x) => x.id === state.region);
        if (r) map.flyToBounds([[r.bbox[1], r.bbox[0]], [r.bbox[3], r.bbox[2]]], { duration: 1.1 });
    }

    function pfzList() {
        const feats = ((latest && latest.geojson && latest.geojson.features) || []).filter((f) => f.properties.layer === "pfz_zone");
        return feats.map((f) => {
            const p = f.properties;
            const ring = f.geometry.coordinates[0];
            const c = ring.slice(0, -1).reduce((a, x) => [a[0] + x[0], a[1] + x[1]], [0, 0]).map((v) => v / Math.max(1, ring.length - 1));
            const extra = scoreByName[p.name] || {};
            return { ...p, center: extra.center_point || c, score: extra.suitability_score };
        }).sort((a, b) => rank(a.safety) - rank(b.safety) || (b.score ?? 0) - (a.score ?? 0) || (a.distance_km ?? 0) - (b.distance_km ?? 0));
    }

    function renderPfzLabels() {
        labels.clearLayers();
        pfzList().forEach((p, i) => {
            const score = p.score !== undefined ? `<em>${Math.round(p.score * 100)}%</em>` : "";
            L.marker([p.center[1], p.center[0]], {
                interactive: false, keyboard: false,
                icon: L.divIcon({ className: "ops-pfz-label", html: `<span class="ops-pfz-tag ${escapeHTML(p.safety)}" data-pfz="${i}">#${i + 1} ${escapeHTML(shortSpecies(p))}${score}</span>`, iconSize: [0, 0] }),
            }).addTo(labels);
        });
        const on = $('#opsLayers button[data-layer="pfz_zone"]').classList.contains("on");
        if (!on) map.removeLayer(labels);
    }

    // Safe zones first: a fisherman should never see a restricted zone ranked above a safe one.
    const rank = (s) => ({ SAFE: 0, CAUTION: 1 }[s] ?? 2);
    const shortSpecies = (p) => String(p.species || p.name || "").split(",")[0].trim();

    function toggleLayer(btn) {
        if (btn.dataset.base === "sat") {
            const on = !btn.classList.contains("on");
            btn.classList.toggle("on", on);
            if (on) { map.addLayer(bases.sat); bases.sat.bringToBack(); map.removeLayer(bases.dark); }
            else { map.addLayer(bases.dark); bases.dark.bringToBack(); map.removeLayer(bases.sat); }
            return;
        }
        const g = groups[btn.dataset.layer];
        if (!g) return;
        const on = !btn.classList.contains("on");
        btn.classList.toggle("on", on);
        if (on) map.addLayer(g); else map.removeLayer(g);
        if (btn.dataset.layer === "pfz_zone") { if (on) map.addLayer(labels); else map.removeLayer(labels); }
    }

    // ---------------------------------------------------------- instruments
    const toNum = (v) => { const n = parseFloat(String(v ?? "").replace(/[^\d.-]/g, "")); return Number.isFinite(n) ? n : null; };

    function buildGaugeScaffold() {
        const svg = $("#opsVerdict svg");
        const defs = document.createElementNS("http://www.w3.org/2000/svg", "defs");
        svg.prepend(defs);
    }

    // Semicircle gauge: angle -90° (0 m) to +90° (max m).
    const G = { cx: 110, cy: 112, r: 86 };
    function polar(deg, r = G.r) { const a = (deg - 90) * Math.PI / 180; return [G.cx + r * Math.cos(a), G.cy + r * Math.sin(a)]; }
    function arc(d0, d1, r = G.r) { const [x0, y0] = polar(d0, r); const [x1, y1] = polar(d1, r); return `M${x0.toFixed(1)} ${y0.toFixed(1)} A${r} ${r} 0 ${d1 - d0 > 180 ? 1 : 0} 1 ${x1.toFixed(1)} ${y1.toFixed(1)}`; }

    function renderGauge(hs) {
        const [safe, nogo] = LIMITS[state.vessel] || LIMITS.class_b;
        const max = Math.ceil(nogo * 1.5 * 2) / 2;
        const deg = (m) => -90 + 180 * Math.min(1, Math.max(0, m / max));
        const ns = "http://www.w3.org/2000/svg";
        const bands = $("#opsGaugeBands");
        bands.replaceChildren();
        [[0, safe, "#2fe08a"], [safe, nogo, "#ffb020"], [nogo, max, "#ff4d5e"]].forEach(([a, b, c]) => {
            const p = document.createElementNS(ns, "path");
            p.setAttribute("d", arc(deg(a) + 0.8, deg(b) - 0.8));
            p.setAttribute("class", "band");
            p.setAttribute("stroke", c);
            p.setAttribute("stroke-opacity", "0.9");
            p.setAttribute("stroke-linecap", "butt");
            bands.append(p);
        });
        const ticks = $("#opsGaugeTicks");
        ticks.replaceChildren();
        for (let m = 0; m <= max + 1e-9; m += max <= 3 ? 0.25 : 0.5) {
            const major = Math.abs(m - Math.round(m)) < 1e-9;
            const [x0, y0] = polar(deg(m), G.r - 10);
            const [x1, y1] = polar(deg(m), G.r - (major ? 18 : 14));
            const t = document.createElementNS(ns, "line");
            Object.entries({ x1: x0, y1: y0, x2: x1, y2: y1, class: "tick" }).forEach(([k, v]) => t.setAttribute(k, v));
            ticks.append(t);
            if (major) {
                const [lx, ly] = polar(deg(m), G.r - 27);
                const tx = document.createElementNS(ns, "text");
                Object.entries({ x: lx, y: ly + 3, "text-anchor": "middle", class: "tick-label" }).forEach(([k, v]) => tx.setAttribute(k, v));
                tx.textContent = `${m}`;
                ticks.append(tx);
            }
        }
        $("#opsGaugeNeedle").style.transform = `rotate(${hs === null ? -90 : deg(hs)}deg)`;
        $("#opsLimit").textContent = `${VESSEL_NAME[state.vessel]} · safe < ${safe} m · no-go ≥ ${nogo} m`;
    }

    function buildCompassTicks() {
        const g = $("#opsCompassTicks");
        const ns = "http://www.w3.org/2000/svg";
        for (let a = 0; a < 360; a += 30) {
            const r = (a - 90) * Math.PI / 180;
            const l = document.createElementNS(ns, "line");
            Object.entries({ x1: 50 + 38 * Math.cos(r), y1: 50 + 38 * Math.sin(r), x2: 50 + 44 * Math.cos(r), y2: 50 + 44 * Math.sin(r), class: "ct" }).forEach(([k, v]) => l.setAttribute(k, v));
            g.append(l);
        }
    }

    function renderInstruments() {
        const km = latest.key_metrics || {};
        const status = km.go_nogo_status || "UNKNOWN";
        const hs = toNum(km.wave_hs_m);
        const stamp = $("#opsStamp");
        stamp.textContent = localVerdict(status);
        stamp.className = `ops-stamp ${status}`;
        $("#opsHs").textContent = hs === null ? "—" : hs.toFixed(1);
        $("#opsHarbor").textContent = km.reference_harbor || ORCA.regionLabel(state.region);
        renderGauge(hs);

        // Tiles
        const tide = latest.tide_summary || {};
        const ser = series || {};
        const i = Number($("#opsHour").value);
        const gust = ser.wind_gusts_knots ? ser.wind_gusts_knots[i] : null;
        const alerts = latest.alerts || [];
        const light = km.lightning_risk || "—";
        // Query responses omit mean Chl-a; fall back to the sector overview reading.
        const chl = km.mean_chl ?? (overview[state.region] || {}).chl_mg_m3;
        const tiles = [
            ["Wind", km.wind_knots || "—", gust !== null && gust !== undefined ? `gusts ${gust} kt` : "", toNum(km.wind_knots) >= 22 ? "hot" : ""],
            ["Sea temp", km.sst_core_temp || "—", km.max_gradient ? `front ${km.max_gradient} °C/km` : "", ""],
            ["Chlorophyll", chl !== undefined && chl !== null ? `${chl}` : "—", "mg/m³ mean", ""],
            ["Tide", tide.tide_phase ? tide.tide_phase.split(" ")[0] : "—", tide.next_high_tide ? `high ${istTime(tide.next_high_tide.time)}` : "", ""],
            ["Lightning", light, "convective risk", light === "HIGH" ? "bad" : light === "MODERATE" ? "hot" : ""],
            ["Alerts", String(alerts.length), alerts[0] ? (alerts[0].classification || alerts[0].type || "") : "none active", alerts.length ? "hot" : ""],
        ];
        $("#opsTiles").replaceChildren(...tiles.map(([k, v, s, cls]) =>
            el("div", { class: `ops-tile ${cls}`, title: `${k}: ${v} ${s}` }, el("span", { text: k }), el("b", { text: v }), el("small", { text: s || " " }))));

        // Route compass
        const route = latest.safe_route || {};
        const card = $("#opsRoute");
        if (route.route_available && status !== "NO-GO") {
            const deg = toNum(route.initial_bearing);
            $("#opsCompassNeedle").style.transform = `rotate(${deg ?? 0}deg)`;
            $("#opsBearing").textContent = String(route.initial_bearing || "—");
            $("#opsRouteMeta").textContent = `${route.total_distance_km} km → ${shortSpecies({ name: route.target_pfz_name })} · from ${route.landmark_reference || "harbour"}`;
            card.classList.remove("hold");
        } else {
            $("#opsCompassNeedle").style.transform = "rotate(0deg)";
            $("#opsBearing").textContent = ORCA.i18n().cockpitHold || "HOLD";
            $("#opsRouteMeta").textContent = status === "NO-GO" ? "No route under NO-GO — remain in harbour" : (route.reason || "No safe route available");
            card.classList.add("hold");
        }

        // PFZ list
        const list = pfzList();
        $("#opsPfzCount").textContent = list.length ? `${km.safe_pfz_count ?? list.length} safe of ${list.length}` : "";
        $("#opsPfz").replaceChildren(...(list.length ? list.map((p, idx) => el("li", {
            class: p.safety, tabindex: "0",
            onclick: () => focusPfz(p, idx), onkeydown: (e) => { if (e.key === "Enter") focusPfz(p, idx); },
        },
        el("div", { class: "t" }, el("b", { text: shortSpecies(p) }), el("span", { text: p.score !== undefined ? `${Math.round(p.score * 100)}%` : localVerdict(p.safety) })),
        el("div", { class: "s", text: `${p.distance_km} km · ${p.bearing} · ${p.depth || ""}` }),
        el("div", { class: "bar" }, el("i", { style: `width:${Math.round((p.score ?? 0.5) * 100)}%` })))) : [el("li", { class: "ops-empty", text: "No candidate fishing zones in this window." })]));

        // Feeds
        const prov = latest.provenance || [];
        $("#opsFeeds").replaceChildren(...prov.map((p) => el("span", { class: p.is_live ? "live" : "", title: `${p.dataset} · ${p.access_tier}${p.note ? ` · ${p.note}` : ""}`, text: `${p.is_live ? "●" : "○"} ${p.agency}` })));
    }

    function focusPfz(p, idx) {
        map.flyTo([p.center[1], p.center[0]], Math.max(map.getZoom(), 9.5), { duration: 0.9 });
        $$("#opsPfz li").forEach((li, i) => li.classList.toggle("active", i === idx));
        $$(".ops-pfz-tag").forEach((t) => t.classList.toggle("active", t.dataset.pfz === String(idx)));
    }

    // ------------------------------------------------------------ forecast
    const istTime = (t) => new Date(`${t}Z`).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" });
    const istDay = (t) => new Date(`${t}Z`).toLocaleDateString("en-IN", { weekday: "short", day: "2-digit", timeZone: "Asia/Kolkata" });

    function drawChart() {
        const svg = $("#opsChart");
        const wrap = svg.parentElement;
        if (!series || !series.time || !wrap.clientWidth) return;
        const W = 1000, H = 100, n = series.time.length;
        const wave = series.wave_height_m.map((v) => v ?? 0);
        const wind = (series.wind_speed_knots || []).map((v) => v ?? 0);
        const [safe, nogo] = LIMITS[state.vessel] || LIMITS.class_b;
        const ymax = Math.max(nogo * 1.15, ...wave) * 1.05;
        const wmax = Math.max(30, ...wind) * 1.05;
        const x = (i) => (i / (n - 1)) * W;
        const y = (v) => H - (v / ymax) * H;
        const yw = (v) => H - (v / wmax) * H;
        const pts = wave.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`);
        const windPts = wind.map((v, i) => `${x(i).toFixed(1)},${yw(v).toFixed(1)}`);
        // day boundaries at IST midnight
        const days = [];
        series.time.forEach((t, i) => { if (i && istTime(t) === "00:00") days.push(i); });
        svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
        svg.innerHTML = `
            <defs><linearGradient id="opsWaveGrad" x1="0" x2="0" y1="0" y2="1">
                <stop offset="0" stop-color="#38e1ff" stop-opacity=".45"/><stop offset="1" stop-color="#38e1ff" stop-opacity="0"/></linearGradient></defs>
            <rect class="zone nogo" x="0" y="0" width="${W}" height="${Math.max(0, y(nogo))}"/>
            <rect class="zone caution" x="0" y="${y(nogo)}" width="${W}" height="${y(safe) - y(nogo)}"/>
            <rect class="zone safe" x="0" y="${y(safe)}" width="${W}" height="${H - y(safe)}"/>
            ${days.map((i) => `<line class="day" x1="${x(i)}" x2="${x(i)}" y1="0" y2="${H}"/>`).join("")}
            <path class="area" d="M0,${H} L${pts.join(" L")} L${W},${H} Z"/>
            <polyline class="wind" points="${windPts.join(" ")}"/>
            <polyline class="line" points="${pts.join(" ")}"/>
            <line class="cursor" id="opsCursor" x1="0" x2="0" y1="0" y2="${H}"/>`;
        let lab = wrap.querySelector(".ops-chart-labels");
        if (!lab) { lab = el("div", { class: "ops-chart-labels" }); wrap.append(lab); }
        lab.replaceChildren(...[0, ...days].map((i) => el("span", { style: `left:${(i / (n - 1)) * 100}%`, text: istDay(series.time[i]) })));
        let dot = wrap.querySelector(".ops-chart-dot");
        if (!dot) { dot = el("div", { class: "ops-chart-dot" }); wrap.append(dot); }
        drawChart.geom = { n, ymax };
        setHour(Number($("#opsHour").value), false);
    }

    function setHour(h, load) {
        const r = $("#opsHour");
        r.value = String(h);
        if (series && series.time && series.time[h]) {
            const n = series.time.length;
            const pct = (h / (n - 1)) * 100;
            const cur = $("#opsCursor");
            if (cur) { const xv = (h / (n - 1)) * 1000; cur.setAttribute("x1", xv); cur.setAttribute("x2", xv); }
            const wave = series.wave_height_m[h];
            const dot = r.parentElement.querySelector(".ops-chart-dot");
            if (dot && drawChart.geom) { dot.style.left = `${pct}%`; dot.style.top = `${100 - ((wave ?? 0) / drawChart.geom.ymax) * 100}%`; }
            const t = series.time[h];
            $("#opsWhen").textContent = `${h === 0 ? "Now" : `+${h} h`} · ${istDay(t)} ${istTime(t)} IST`;
            $("#opsReadout").textContent = `Hs ${wave ?? "—"} m · wind ${series.wind_speed_knots?.[h] ?? "—"} kt · gust ${series.wind_gusts_knots?.[h] ?? "—"} kt · SST ${series.sst_c?.[h] ?? "—"} °C`;
        }
        if (load) {
            clearTimeout(hourTimer);
            hourTimer = setTimeout(() => loadLayers(false), playTimer ? 0 : 220);
        }
    }

    function togglePlay() {
        const btn = $("#opsPlay");
        if (playTimer) { clearInterval(playTimer); playTimer = null; btn.setAttribute("aria-pressed", "false"); return; }
        btn.setAttribute("aria-pressed", "true");
        if (Number($("#opsHour").value) >= 69) setHour(0, true);
        playTimer = setInterval(() => {
            const next = Number($("#opsHour").value) + 3;
            if (next > 71) { togglePlay(); return; }
            setHour(next, !layersInFlight);
        }, 1100);
    }

    // -------------------------------------------------------- conversation
    function setPersona(p, silent) {
        setState({ persona: p });
        document.body.dataset.persona = p;
        $$(".ops-persona button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.persona === p)));
        $("#opsPrompts").replaceChildren(...PROMPTS[p].map((q) => el("button", { type: "button", text: q, title: q, onclick: () => submit(q) })));
        if (!silent) note(`Persona · ${{ fisherman: "Fisher", authority: "Port authority", researcher: "Researcher" }[p]}`);
    }

    function welcome() {
        $("#opsChat").append(el("div", { class: "ops-welcome" },
            el("h2", { html: "Ask the sea, <span>in your language.</span>" }),
            el("p", { text: "Six agents read live satellite and forecast data, check your boat's limits and the boundaries, then answer with evidence. Pick a sector above, or try a question below." })));
    }

    function note(t) { $("#opsChat").append(el("p", { class: "ops-note", text: `— ${t} —` })); scroll(); }
    function scroll() { const c = $("#opsChat"); c.scrollTop = c.scrollHeight; }

    function pipe(i, cls) {
        const items = $$("#opsPipe li");
        items.forEach((li, k) => {
            li.classList.remove("active", "error");
            if (cls === "reset") li.classList.remove("done");
            else if (k < i) li.classList.add("done");
        });
        if (cls === "reset") { items[0].classList.add("active"); $("#opsPipe").style.setProperty("--prog", "0%"); return; }
        if (cls === "error") { if (items[i]) items[i].classList.add("error"); return; }
        if (cls === "done") { items.forEach((li) => li.classList.add("done")); $("#opsPipe").style.setProperty("--prog", "100%"); return; }
        if (items[i]) items[i].classList.add("active");
        $("#opsPipe").style.setProperty("--prog", `${(i / 5) * 100}%`);
    }

    async function submit(query) {
        if (busy) return;
        busy = true;
        $("#opsSend").disabled = true;
        $("#opsInput").value = "";
        $("#opsInput").style.height = "auto";
        setTab("ask");
        $("#opsChat").append(el("div", { class: "ops-msg-user", text: query }));
        const thinking = el("div", { class: "ops-thinking" }, el("span", { class: "ops-spin" }), el("span", { text: "Supervisor is planning…" }));
        $("#opsChat").append(thinking);
        scroll();
        pipe(0, "reset");
        let step = 0;

        const body = { query, session_id: state.sessionId, persona: state.persona, vessel_class: state.vessel, language: state.language, target_region: state.region };
        let result = null;
        try {
            await apiStream("/api/query/stream", body, (ev) => {
                if (ev.type === "trace") {
                    const s = STEP_OF[ev.step.agent];
                    if (s !== undefined && s >= step) { step = s; pipe(s); }
                    thinking.lastChild.textContent = `${ev.step.agent.replace(/Agent$/, "")}: ${ev.step.action}`;
                } else if (ev.type === "result") result = ev.data;
                else if (ev.type === "error") throw new Error(ev.detail);
            });
            if (!result) throw new Error("Stream ended without a result");
        } catch (streamErr) {
            try { result = await api("/api/query", { method: "POST", body }); }
            catch (e) {
                thinking.remove();
                pipe(step, "error");
                $("#opsChat").append(el("div", { class: "ops-answer" }, el("div", { class: "ops-answer-body" }, el("p", {}, el("strong", { text: "ORCA could not complete this request. " }), e.message || String(streamErr)))));
                busy = false; $("#opsSend").disabled = false; scroll();
                return;
            }
        }
        thinking.remove();
        pipe(5, "done");
        setState({ sessionId: result.session_id, detectedLang: result.detected_language });
        $("#opsChat").append(answerCard(result, query));
        scroll();
        if (result.intent_category !== "out_of_scope" && result.spatial_data && (result.spatial_data.features || []).length) {
            apply({ geojson: result.spatial_data, key_metrics: result.key_metrics, tide_summary: result.tide_summary, safe_route: result.safe_route, alerts: result.alerts, provenance: result.provenance }, true);
            store.set(`bundle_${state.region}`, { savedAt: Date.now(), data: latest });
        }
        busy = false;
        $("#opsSend").disabled = false;
    }

    function answerCard(r, query) {
        const km = r.key_metrics || {};
        const status = r.intent_category === "out_of_scope" ? "OUT_OF_SCOPE" : (km.go_nogo_status || "UNKNOWN");
        const vern = r.detected_language !== "en" && r.vernacular_text;
        const text = vern ? r.vernacular_text : r.advisory_text;
        lastVoice = { text: r.voice_transcript || text, lang: r.detected_language };
        const parts = [
            el("div", { class: "ops-answer-head" },
                el("div", { class: "ops-meta" },
                    el("b", { text: km.reference_harbor && km.reference_harbor !== "N/A" ? km.reference_harbor : "ORCA" }),
                    el("span", { text: `${String(r.intent_category).replace(/_/g, " ")} · ${r.detected_language} · ${(r.execution_time_ms / 1000).toFixed(1)} s` })),
                el("span", { class: `ops-chip ${status}`, text: status === "OUT_OF_SCOPE" ? "OFF-TOPIC" : localVerdict(status) })),
            el("div", { class: "ops-answer-body", html: renderMarkdown(text, r.citations) }),
        ];
        if (r.llm_summary) parts.push(el("div", { class: "ops-ai" }, el("span", { text: "Grounded summary · cited" }), el("div", { html: renderMarkdown(r.llm_summary, r.citations) })));
        if (vern && r.advisory_text && r.advisory_text !== r.vernacular_text) parts.push(collapse("English original", el("div", { class: "ops-answer-body", html: renderMarkdown(r.advisory_text, r.citations) })));
        if (r.citations && r.citations.length) {
            parts.push(collapse(`Evidence · ${r.citations.length} passage${r.citations.length > 1 ? "s" : ""}`, el("div", {}, ...r.citations.map((c) =>
                el("div", { class: "ops-evi" }, el("span", { class: "cite", text: c.ref }), " ", el("b", { text: c.title }), el("small", { text: `${c.category} · ${c.source}` }), c.text)))));
        }
        if (r.agent_trace && r.agent_trace.length) {
            parts.push(collapse(`How ORCA decided · ${r.agent_trace.length} steps`, el("div", {},
                el("ul", { class: "ops-trace" }, ...r.agent_trace.map((s) => el("li", {}, el("b", { text: `${s.timestamp} · ${s.agent}` }), s.thought))),
                el("div", { class: "ops-prov" }, ...(r.provenance || []).map((p) => el("span", { class: p.is_live ? "live" : "", title: p.dataset, text: `${p.is_live ? "●" : "○"} ${p.agency}` }))))));
        }
        const up = el("button", { type: "button", text: "👍" , title: "Helpful" });
        const down = el("button", { type: "button", text: "👎", title: "Not helpful" });
        const fb = async (rating, btn) => {
            try {
                await api("/api/feedback", { method: "POST", body: { session_id: r.session_id, query, persona: state.persona, rating } });
                up.disabled = down.disabled = true; btn.classList.add("picked"); toast("Thanks — feedback recorded.");
            } catch (e) { toast(`Feedback not saved: ${e.message}`); }
        };
        up.addEventListener("click", () => fb(1, up));
        down.addEventListener("click", () => fb(-1, down));
        parts.push(el("div", { class: "ops-actions" },
            el("button", { type: "button", text: "🔊 Listen", onclick: () => { if (!speak(r.voice_transcript || text, r.detected_language)) toast("Speech is not available in this browser."); } }),
            up, down, el("span", { class: "ops-conf", text: `confidence ${Math.round((r.confidence_score || 0) * 100)}%` })));
        if (r.official_disclaimer) parts.push(el("p", { class: "ops-disclaimer", text: r.official_disclaimer }));
        return el("article", { class: "ops-answer" }, ...parts);
    }

    function collapse(title, body) { return el("details", { class: "ops-collapse" }, el("summary", { text: title }), body); }

    function initVoice() {
        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        const btn = $("#opsMic");
        if (!SR) { btn.hidden = true; return; }
        const rec = new SR();
        rec.onresult = (e) => submit(e.results[0][0].transcript);
        rec.onend = () => btn.classList.remove("listening");
        rec.onerror = () => { btn.classList.remove("listening"); toast("Voice input stopped. Check microphone permission."); };
        btn.addEventListener("click", () => {
            rec.lang = ORCA.speechLang(state.language === "auto" ? "en" : state.language);
            btn.classList.add("listening");
            try { rec.start(); } catch { btn.classList.remove("listening"); }
        });
    }

    // ------------------------------------------------------ command palette
    function commands() {
        const cmds = [];
        SECTORS.forEach(([id, name]) => cmds.push({ k: "◎", label: `Go to ${name}`, hint: ORCA.regionLabel(id), group: "sector", run: () => selectRegion(id) }));
        Object.entries(VESSEL_NAME).forEach(([id, name]) => cmds.push({ k: id.slice(-1).toUpperCase(), label: `Assess for ${name}`, group: "vessel", run: () => { setState({ vessel: id }); syncControls(); loadLayers(false); loadOverview(); } }));
        [["fisherman", "Fisher"], ["authority", "Port authority"], ["researcher", "Researcher"]].forEach(([id, n]) => cmds.push({ k: "☺", label: `Persona: ${n}`, group: "persona", run: () => setPersona(id) }));
        cmds.push({ k: "▶", label: playTimer ? "Pause forecast playback" : "Play 72-hour forecast", group: "forecast", run: togglePlay });
        cmds.push({ k: "⟲", label: "Reset forecast to now", group: "forecast", run: () => setHour(0, true) });
        cmds.push({ k: "◐", label: "Toggle satellite imagery", group: "map", run: () => toggleLayer($('#opsLayers button[data-base="sat"]')) });
        cmds.push({ k: "⌂", label: "Fit map to sector", group: "map", run: flyHome });
        cmds.push({ k: "⎈", label: "Open at-sea cockpit", hint: "offline GPS boundary watch", group: "tools", run: () => { location.hash = "#/console?cockpit=1"; } });
        [["board", "National status board"], ["bulletins", "Bulletins (draft & approve)"], ["lab", "Scenario lab (what-if)"], ["knowledge", "Knowledge graph & search"], ["evaluation", "Evaluation & benchmark"]].forEach(([v, n]) =>
            cmds.push({ k: "↗", label: n, hint: "bulletin mode", group: "open", run: () => { location.hash = `#/${v}`; } }));
        PROMPTS[state.persona].forEach((q) => cmds.push({ k: "?", label: q, group: "ask", run: () => submit(q) }));
        return cmds;
    }

    function openPalette() {
        $("#opsPalette").hidden = false;
        const inp = $("#opsPaletteInput");
        inp.value = "";
        renderPalette();
        setTimeout(() => inp.focus(), 10);
    }
    function closePalette() { $("#opsPalette").hidden = true; }

    function renderPalette() {
        const q = $("#opsPaletteInput").value.trim().toLowerCase();
        const all = commands();
        paletteItems = q ? all.filter((c) => `${c.label} ${c.hint || ""} ${c.group}`.toLowerCase().includes(q)) : all;
        if (q) paletteItems.push({ k: "↵", label: `Ask ORCA: “${$("#opsPaletteInput").value.trim()}”`, group: "ask", run: () => submit($("#opsPaletteInput").value.trim()) });
        paletteSel = 0;
        $("#opsPaletteList").replaceChildren(...paletteItems.slice(0, 40).map((c, i) => el("li", {
            role: "option", "aria-selected": String(i === 0),
            onclick: () => runPalette(i), onmousemove: () => selPalette(i),
        }, el("span", { class: "k", text: c.k }), c.label, el("small", { text: c.hint || c.group }))));
    }
    function selPalette(i) {
        paletteSel = i;
        $$("#opsPaletteList li").forEach((li, k) => li.setAttribute("aria-selected", String(k === i)));
        const li = $$("#opsPaletteList li")[i];
        if (li) li.scrollIntoView({ block: "nearest" });
    }
    function runPalette(i) { const c = paletteItems[i]; closePalette(); if (c) c.run(); }
    function paletteKeys(e) {
        const n = Math.min(paletteItems.length, 40);
        if (e.key === "ArrowDown") { e.preventDefault(); selPalette((paletteSel + 1) % Math.max(1, n)); }
        else if (e.key === "ArrowUp") { e.preventDefault(); selPalette((paletteSel - 1 + n) % Math.max(1, n)); }
        else if (e.key === "Enter") { e.preventDefault(); runPalette(paletteSel); }
        else if (e.key === "Escape") { e.preventDefault(); closePalette(); }
    }

    function globalKeys(e) {
        if (document.body.dataset.view !== "ops") return;
        const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement && document.activeElement.tagName);
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); $("#opsPalette").hidden ? openPalette() : closePalette(); return; }
        if (e.key === "Escape" && !$("#opsPalette").hidden) { closePalette(); return; }
        if (typing) return;
        if (e.key === "/") { e.preventDefault(); setTab("ask"); $("#opsInput").focus(); }
        else if (e.key === " ") { e.preventDefault(); togglePlay(); }
        else if (e.key === "ArrowRight" && e.shiftKey) setHour(Math.min(71, Number($("#opsHour").value) + 3), true);
        else if (e.key === "ArrowLeft" && e.shiftKey) setHour(Math.max(0, Number($("#opsHour").value) - 3), true);
    }

    ORCA.views.ops = { init, show };
})();
