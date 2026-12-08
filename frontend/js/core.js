// ORCA core: shared state, API client, formatting and map helpers.
(function () {
    const API_BASE =
        window.location.protocol === "file:" || ["3000", "5173", "5500", "5501"].includes(window.location.port)
            ? "http://127.0.0.1:8000"
            : "";

    const store = {
        get(key, fallback) {
            try {
                const v = localStorage.getItem(`orca_${key}`);
                return v === null ? fallback : JSON.parse(v);
            } catch {
                return fallback;
            }
        },
        set(key, value) {
            try { localStorage.setItem(`orca_${key}`, JSON.stringify(value)); } catch { /* storage full or disabled */ }
        },
        remove(key) {
            try { localStorage.removeItem(`orca_${key}`); } catch { /* ignore */ }
        },
    };

    const state = {
        region: store.get("region", "bay_of_bengal"),
        persona: store.get("persona", "fisherman"),
        vessel: store.get("vessel", "class_b"),
        language: store.get("language", "auto"),
        sessionId: store.get("session", null),
        regions: [],
        health: null,
    };

    async function api(path, { method = "GET", body, signal } = {}) {
        const res = await fetch(`${API_BASE}${path}`, {
            method,
            signal,
            headers: body ? { "Content-Type": "application/json" } : undefined,
            body: body ? JSON.stringify(body) : undefined,
        });
        if (!res.ok) {
            let detail = `${res.status} ${res.statusText}`;
            try {
                const j = await res.json();
                if (j && j.detail) detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
            } catch { /* non-JSON error */ }
            throw new Error(detail);
        }
        return res.json();
    }

    /** POST that consumes a Server-Sent Events stream; calls onEvent for every parsed `data:` frame. */
    async function apiStream(path, body, onEvent) {
        const res = await fetch(`${API_BASE}${path}`, {
            method: "POST",
            headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
            body: JSON.stringify(body),
        });
        if (!res.ok || !res.body) {
            let detail = `${res.status} ${res.statusText}`;
            try { const j = await res.json(); if (j.detail) detail = j.detail; } catch { /* ignore */ }
            throw new Error(detail);
        }
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buf = "";
        for (;;) {
            const { value, done } = await reader.read();
            if (done) break;
            buf += decoder.decode(value, { stream: true });
            let idx;
            while ((idx = buf.indexOf("\n\n")) >= 0) {
                const frame = buf.slice(0, idx);
                buf = buf.slice(idx + 2);
                const line = frame.split("\n").find((l) => l.startsWith("data: "));
                if (!line) continue;
                try { onEvent(JSON.parse(line.slice(6))); } catch { /* malformed frame */ }
            }
        }
    }

    // ---------- DOM & formatting ----------
    const $ = (sel, root = document) => root.querySelector(sel);
    const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

    function el(tag, attrs = {}, ...children) {
        const node = document.createElement(tag);
        for (const [k, v] of Object.entries(attrs || {})) {
            if (v === null || v === undefined || v === false) continue;
            if (k === "class") node.className = v;
            else if (k === "text") node.textContent = v;
            else if (k === "html") node.innerHTML = v; // only ever used with escaped/controlled markup
            else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
            else node.setAttribute(k, v === true ? "" : v);
        }
        for (const c of children.flat()) {
            if (c === null || c === undefined || c === false) continue;
            node.append(c instanceof Node ? c : document.createTextNode(String(c)));
        }
        return node;
    }

    function escapeHTML(str) {
        return String(str ?? "").replace(/[&<>'"]/g, (t) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" }[t]));
    }

    /** Minimal, safe markdown: input is escaped first, then a small set of patterns is re-introduced. */
    function inlineMd(escaped, citations) {
        let s = escaped
            .replace(/`([^`]+)`/g, "<code>$1</code>")
            .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
            .replace(/(^|[\s(])\*([^*\s][^*]*?)\*(?=[\s).,;:]|$)/g, "$1<em>$2</em>");
        s = s.replace(/\[K(\d+)\]/g, (m, n) => {
            const c = (citations || [])[Number(n) - 1];
            const title = c ? escapeHTML(`${c.title} — ${c.source}`) : "Knowledge passage";
            return `<span class="cite" title="${title}">K${n}</span>`;
        });
        return s;
    }

    function renderMarkdown(text, citations) {
        const lines = String(text || "").split("\n");
        const out = [];
        let list = null;
        const flush = () => { if (list) { out.push(`<ul>${list.join("")}</ul>`); list = null; } };
        for (const raw of lines) {
            const line = raw.trimEnd();
            const esc = escapeHTML(line.trim());
            if (!line.trim()) { flush(); continue; }
            if (/^#{1,4}\s/.test(line.trim())) { flush(); out.push(`<h4>${inlineMd(esc.replace(/^#{1,4}\s/, ""), citations)}</h4>`); continue; }
            const m = line.match(/^(\s*)[-•]\s+(.*)$/);
            if (m) {
                (list = list || []).push(`<li>${inlineMd(escapeHTML(m[2]), citations)}</li>`);
                continue;
            }
            flush();
            out.push(`<p>${inlineMd(esc, citations)}</p>`);
        }
        flush();
        return out.join("");
    }

    function toast(msg, ms = 3600) {
        const t = $("#toast");
        t.textContent = msg;
        t.hidden = false;
        clearTimeout(toast._t);
        toast._t = setTimeout(() => { t.hidden = true; }, ms);
    }

    function verdictChip(v) {
        const val = v || "UNKNOWN";
        return el("span", { class: `chip v-${val}`, text: localVerdict(val) });
    }

    function localVerdict(v) {
        const t = i18n();
        return (t.verdict && t.verdict[v]) || v;
    }

    function i18n() {
        const lang = state.language !== "auto" ? state.language : (state.detectedLang || "en");
        const all = window.ORCA_I18N || {};
        return all[lang] || all.en || {};
    }

    function translateSpecies(csv) {
        const dict = i18n().species || {};
        return String(csv || "").split(",").map((s) => dict[s.trim()] || s.trim()).filter(Boolean).join(", ");
    }

    const fmtTime = (d = new Date()) => d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" });
    const fmtDateTime = (ts) => new Date(ts * 1000).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" });
    const num = (v, d = 1) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(d));
    const regionLabel = (id) => (state.regions.find((r) => r.id === id) || {}).label || id;

    function fillRegionSelect(select, value) {
        select.replaceChildren(...state.regions.map((r) => el("option", { value: r.id, text: r.label })));
        select.value = value || state.region;
    }

    function setState(patch) {
        Object.assign(state, patch);
        if ("region" in patch) store.set("region", state.region);
        if ("persona" in patch) store.set("persona", state.persona);
        if ("vessel" in patch) store.set("vessel", state.vessel);
        if ("language" in patch) store.set("language", state.language);
        if ("sessionId" in patch) (state.sessionId ? store.set("session", state.sessionId) : store.remove("session"));
        document.dispatchEvent(new CustomEvent("orca:state", { detail: patch }));
    }

    // ---------- Map helpers ----------
    function baseMap(elementId, opts = {}) {
        const map = L.map(elementId, { zoomControl: false, attributionControl: true, worldCopyJump: false, ...opts });
        L.control.zoom({ position: "topright" }).addTo(map);
        // Esri Ocean basemap: bathymetric shading gives a nautical-chart feel.
        L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Base/MapServer/tile/{z}/{y}/{x}", {
            attribution: "Esri, GEBCO, NOAA, DeLorme",
            maxZoom: 13,
        }).addTo(map);
        L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Reference/MapServer/tile/{z}/{y}/{x}", {
            maxZoom: 13,
            opacity: 0.85,
        }).addTo(map);
        // Offline fallback coastline (also cached by the service worker).
        fetch("assets/india_coastline.geojson")
            .then((r) => (r.ok ? r.json() : null))
            .then((g) => {
                if (g) L.geoJSON(g, { style: { color: "#0b1f3a", weight: 0.6, opacity: 0.35, fillOpacity: 0 }, interactive: false }).addTo(map);
            })
            .catch(() => {});
        return map;
    }

    const VERDICT_COLORS = { SAFE: "#17734a", CAUTION: "#e0700f", "NO-GO": "#b42318", UNKNOWN: "#5b6573" };

    function popup(title, rows) {
        return `<span class="pop-title">${escapeHTML(title)}</span>` +
            rows.filter((r) => r[1] !== undefined && r[1] !== null && r[1] !== "")
                .map(([k, v]) => `<div class="pop-row"><span>${escapeHTML(k)}</span><span>${escapeHTML(v)}</span></div>`).join("");
    }

    const LAYER_THEMES = {
        light: {
            pfzSafe: "#d99a00", pfzSafeFill: "#f2b705", caution: "#e0700f", nogo: "#b42318",
            front: "#0e7490", eddyCyc: "#0e7490", eddyAnti: "#9a5800", chl: "#17734a",
            route: "#0b1f3a", routeClass: "", hazard: "#b42318", mpa: "#6e3caa", imbl: "#b42318",
            harborHtml: '<div class="harbor-icon" style="width:22px;height:22px">⚓</div>', harborSize: 22,
        },
        dark: {
            pfzSafe: "#ffb020", pfzSafeFill: "#ffb020", caution: "#ff8a3d", nogo: "#ff4d5e",
            front: "#38e1ff", eddyCyc: "#38e1ff", eddyAnti: "#ffcf5a", chl: "#3ef0a0",
            route: "#e9fbff", routeClass: "ops-route", hazard: "#ff4d5e", mpa: "#b388ff", imbl: "#ff4d5e",
            harborHtml: '<div class="ops-pin"><i></i><b>⚓</b></div>', harborSize: 34,
        },
    };

    /** Renders ORCA GeoJSON into keyed layer groups. Returns bounds of operational features. */
    function renderOceanLayers(groups, geojson, themeName = "light") {
        const T = LAYER_THEMES[themeName] || LAYER_THEMES.light;
        Object.values(groups).forEach((g) => g.clearLayers());
        const bounds = L.latLngBounds([]);
        for (const f of (geojson && geojson.features) || []) {
            const p = f.properties || {};
            const t = p.layer;
            const g = f.geometry || {};
            const ll = (c) => [c[1], c[0]];
            let layer = null;
            let group = groups[t];
            if (t === "harbor") {
                layer = L.marker(ll(g.coordinates), {
                    icon: L.divIcon({ className: "", html: T.harborHtml, iconSize: [T.harborSize, T.harborSize], iconAnchor: [T.harborSize / 2, T.harborSize / 2] }),
                    title: p.name,
                }).bindPopup(popup(p.name, [["Landmark", p.landmark], ["State", p.state], ["Registered craft", p.vessels_active]]));
                bounds.extend(ll(g.coordinates));
            } else if (t === "pfz_zone") {
                const color = p.safety === "SAFE" ? T.pfzSafe : p.safety === "CAUTION" ? T.caution : T.nogo;
                layer = L.polygon(g.coordinates[0].map(ll), { color, weight: 2, fillColor: color === T.pfzSafe ? T.pfzSafeFill : color, fillOpacity: themeName === "dark" ? 0.26 : 0.38 })
                    .bindPopup(popup(p.name, [
                        ["Status", localVerdict(p.safety)], ["Bearing", p.bearing], ["Distance", `${p.distance_km} km`],
                        ["Depth", p.depth], ["Species", translateSpecies(p.species)], ["SST", `${p.sst} °C`], ["Chl-a", `${p.chl} mg/m³`], ["Wave", `${p.wave_m} m`],
                    ]));
                g.coordinates[0].forEach((c) => bounds.extend(ll(c)));
            } else if (t === "thermal_front") {
                layer = L.polyline(g.coordinates.map(ll), { color: T.front, weight: 3, dashArray: "6 6" })
                    .bindPopup(popup(p.name, [["|∇SST|", `${p.gradient} °C/km`], ["Core SST", p.sst_core], ["Upwelling", p.upwelling]]));
            } else if (t === "eddy_core") {
                group = groups.thermal_front;
                const cyc = String(p.polarity || "").includes("Cyclonic") && !String(p.polarity || "").includes("Anti");
                layer = L.circleMarker(ll(g.coordinates), { radius: 10, color: cyc ? T.eddyCyc : T.eddyAnti, weight: 2, dashArray: "3 3", fillOpacity: 0.12 })
                    .bindPopup(popup(p.name, [["Polarity", p.polarity], ["Okubo–Weiss W", `${p.okubo_weiss}×10⁻¹⁰ s⁻²`], ["Vorticity", `${p.vorticity}×10⁻⁵ s⁻¹`], ["SLA", `${p.sla_m} m`]]));
            } else if (t === "chlorophyll_plume") {
                layer = L.polygon(g.coordinates[0].map(ll), { color: T.chl, weight: 1, fillColor: T.chl, fillOpacity: themeName === "dark" ? 0.14 : 0.22 })
                    .bindPopup(popup(p.name, [["Mean Chl-a", `${p.mean_chl} mg/m³`], ["Plankton", p.density]]));
            } else if (t === "safe_route") {
                layer = L.polyline(g.coordinates.map(ll), { color: T.route, weight: themeName === "dark" ? 3 : 4, opacity: 0.95, className: T.routeClass })
                    .bindPopup(popup(p.name, [["Distance", `${p.distance_km} km`], ["Initial bearing", p.bearing], ["Encroachment", p.zero_encroachment ? "None (verified)" : "Check"]]));
                g.coordinates.forEach((c) => bounds.extend(ll(c)));
            } else if (t === "hazard_zone") {
                layer = L.polygon(g.coordinates[0].map(ll), { color: T.hazard, weight: 1.5, dashArray: "4 4", fillColor: T.hazard, fillOpacity: themeName === "dark" ? 0.2 : 0.28 })
                    .bindPopup(popup(p.name, [["Wave Hs", `${p.wave_height_m} m`], ["Wind", `${p.wind_speed_knots} kt`], ["Level", p.alert_level]]));
            } else if (t === "mpa") {
                group = groups.limits;
                layer = L.polygon(g.coordinates[0].map(ll), { color: T.mpa, weight: 1.5, dashArray: "5 5", fillColor: T.mpa, fillOpacity: 0.14 })
                    .bindPopup(popup(p.name, [["Type", p.type], ["Rule", p.regulation]]));
            } else if (t === "imbl") {
                group = groups.limits;
                layer = L.polyline(g.coordinates.map(ll), { color: T.imbl, weight: 2.5, dashArray: "10 6" })
                    .bindPopup(popup(p.name, [["Alert buffer", `${p.buffer_nm} nm`], ["Rule", p.regulation]]));
            }
            if (layer && group) group.addLayer(layer);
        }
        return bounds;
    }

    function speak(text, lang) {
        if (!("speechSynthesis" in window) || !text) return false;
        window.speechSynthesis.cancel();
        const clean = String(text).replace(/\*\*/g, "").replace(/#+\s/g, "").replace(/\[K\d+\]/g, "").replace(/[-•]\s/g, "");
        const u = new SpeechSynthesisUtterance(clean);
        u.lang = speechLang(lang);
        u.rate = 0.95;
        window.speechSynthesis.speak(u);
        return true;
    }

    function speechLang(lang) {
        return ({ ta: "ta-IN", te: "te-IN", ml: "ml-IN", hi: "hi-IN", gu: "gu-IN", mr: "mr-IN", kn: "kn-IN", or: "or-IN", bn: "bn-IN" })[lang] || "en-IN";
    }

    window.ORCA = {
        API_BASE, api, apiStream, state, setState, store,
        $, $$, el, escapeHTML, renderMarkdown, toast, verdictChip, localVerdict, i18n, translateSpecies,
        fmtTime, fmtDateTime, num, regionLabel, fillRegionSelect,
        baseMap, renderOceanLayers, VERDICT_COLORS, popup, speak, speechLang,
        views: {},
    };
})();
