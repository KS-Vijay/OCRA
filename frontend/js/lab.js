// § 04 Scenario lab: what-if simulation + 72 h forecast and productivity charts.
(function () {
    const { $, el, api, state, toast, renderMarkdown, verdictChip } = ORCA;
    const charts = {};
    let chartsRegion = null;

    function init() {
        ORCA.fillRegionSelect($("#simRegion"), state.region);
        $("#simVessel").value = state.vessel;
        $("#simRegion").addEventListener("change", () => loadCharts());
        document.querySelectorAll('input[name="simType"]').forEach((r) => r.addEventListener("change", () => {
            $("#deltaField").hidden = simType() !== "sst_warming";
        }));
        $("#simDelta").addEventListener("input", (e) => { $("#deltaOut").textContent = `+${Number(e.target.value).toFixed(1)} °C`; });
        $("#simForm").addEventListener("submit", run);
    }

    function show() {
        if (chartsRegion !== $("#simRegion").value) loadCharts();
    }

    const simType = () => document.querySelector('input[name="simType"]:checked').value;

    async function run(e) {
        e.preventDefault();
        const btn = $("#simBtn");
        btn.disabled = true;
        btn.textContent = "Simulating…";
        $("#simResult").replaceChildren(el("div", { class: "thinking" }, el("i"), el("i"), el("i"), el("span", { text: "Running baseline and perturbed agent pipelines…" })));
        try {
            const res = await api("/api/simulate", {
                method: "POST",
                body: {
                    scenario_type: simType(),
                    intensity_delta: Number($("#simDelta").value),
                    target_region: $("#simRegion").value,
                    vessel_class: $("#simVessel").value,
                },
            });
            renderResult(res);
        } catch (err) {
            $("#simResult").replaceChildren(el("p", { class: "muted", text: `Simulation failed: ${err.message}` }));
        } finally {
            btn.disabled = false;
            btn.textContent = "Run scenario";
        }
    }

    function parseNum(v) {
        const n = parseFloat(String(v ?? "").replace(/[^\d.-]/g, ""));
        return Number.isFinite(n) ? n : null;
    }

    function deltaCell(a, b, higherIsWorse) {
        const x = parseNum(a), y = parseNum(b);
        if (x === null || y === null) return el("td", { class: "num", text: "—" });
        const d = y - x;
        if (Math.abs(d) < 1e-9) return el("td", { class: "num muted", text: "no change" });
        const worse = higherIsWorse ? d > 0 : d < 0;
        return el("td", { class: `num ${worse ? "delta-up" : "delta-down"}`, text: `${d > 0 ? "+" : ""}${Number(d.toFixed(2))}` });
    }

    function renderResult(res) {
        const b = res.baseline, s = res.simulation_impact;
        const rows = [
            ["Sea-state verdict", verdictChip(b.go_nogo_status), verdictChip(s.go_nogo_status), el("td", { class: "num", text: b.go_nogo_status === s.go_nogo_status ? "unchanged" : "changed" })],
            ["Mean SST", b.sst_core_temp, s.sst_core_temp, deltaCell(b.sst_core_temp, s.sst_core_temp, true)],
            ["Safe fishing zones", b.safe_pfz_count, s.safe_pfz_count, deltaCell(b.safe_pfz_count, s.safe_pfz_count, false)],
            ["Candidate zones", b.active_pfz_count, s.active_pfz_count, deltaCell(b.active_pfz_count, s.active_pfz_count, false)],
            ["Wave Hs", b.wave_hs_m, s.wave_hs_m, deltaCell(b.wave_hs_m, s.wave_hs_m, true)],
            ["Max wind", b.wind_knots, s.wind_knots, deltaCell(b.wind_knots, s.wind_knots, true)],
            ["Safe route (km)", b.safe_route_km, s.safe_route_km, deltaCell(b.safe_route_km, s.safe_route_km, true)],
        ];
        const table = el("table", { class: "compare" },
            el("thead", {}, el("tr", {}, el("th", { text: "Indicator" }), el("th", { text: "Baseline (now)" }), el("th", { text: "Scenario" }), el("th", { text: "Δ" }))),
            el("tbody", {}, ...rows.map(([k, a, c, d]) => el("tr", {},
                el("th", { scope: "row", text: k, style: "text-transform:none;letter-spacing:0;font-family:inherit;font-size:.86rem;color:var(--ink)" }),
                el("td", { class: "num" }, a ?? "—"), el("td", { class: "num" }, c ?? "—"), d))));

        const title = res.scenario === "sst_warming" ? `Marine heatwave +${Number(res.intensity_delta).toFixed(1)} °C` : "Storm forecast window (+24 h)";
        $("#simStamp").textContent = `${title} · ${ORCA.regionLabel($("#simRegion").value)}`;
        $("#simResult").replaceChildren(
            table,
            res.alerts && res.alerts.length ? el("p", { class: "small", style: "margin-top:12px" }, el("strong", { text: "Scenario alerts: " }), res.alerts.slice(0, 3).map((a) => a.message).join(" · ")) : null,
            el("details", { class: "sim-advisory" }, el("summary", { text: "Researcher advisory under scenario" }), el("div", { class: "advisory-body", html: renderMarkdown(res.updated_advisory) })),
        );
    }

    async function loadCharts() {
        const region = $("#simRegion").value;
        chartsRegion = region;
        $("#chartsSector").textContent = `${ORCA.regionLabel(region)} · loading…`;
        try {
            const d = await api(`/api/layers?region=${region}&vessel_class=${$("#simVessel").value}`);
            if (chartsRegion !== region) return;
            drawCharts(d);
            $("#chartsSector").textContent = `${ORCA.regionLabel(region)} · ${d.key_metrics.reference_harbor}`;
        } catch (e) {
            $("#chartsSector").textContent = "unavailable";
            toast(`Could not load forecast charts: ${e.message}`);
        }
    }

    function drawCharts(d) {
        if (typeof Chart === "undefined") return;
        const fs = d.forecast_series || {};
        const n = Math.min(72, (fs.time || []).length);
        const labels = (fs.time || []).slice(0, n).map((t) => String(t).slice(5, 13).replace("T", " ") + "h");
        Object.values(charts).forEach((c) => c.destroy());

        const css = getComputedStyle(document.body);
        const ink = css.getPropertyValue("--ink").trim() || "#0b1f3a";
        const muted = css.getPropertyValue("--muted").trim() || "#66717f";
        const grid = css.getPropertyValue("--rule-2").trim() || "#e7e0d1";
        Chart.defaults.font.family = "'Noto Sans', system-ui, sans-serif";
        Chart.defaults.color = muted;
        const axis = { ticks: { maxTicksLimit: 7, color: muted, font: { size: 10 } }, grid: { color: grid } };
        const legend = { labels: { boxWidth: 12, color: ink, font: { size: 11 } } };

        charts.wave = new Chart($("#chartWave"), {
            type: "line",
            data: {
                labels,
                datasets: [
                    { label: "Wave Hs (m)", data: (fs.wave_height_m || []).slice(0, n), borderColor: "#0b1f3a", backgroundColor: "rgba(11,31,58,0.08)", fill: true, tension: 0.3, pointRadius: 0, borderWidth: 2 },
                    { label: "Wind gusts (kt)", data: (fs.wind_gusts_knots || []).slice(0, n), borderColor: "#e0700f", tension: 0.3, pointRadius: 0, borderWidth: 1.6, yAxisID: "y1" },
                ],
            },
            options: { responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false }, plugins: { legend }, scales: { x: axis, y: { ...axis, title: { display: true, text: "m" } }, y1: { position: "right", ticks: { color: "#e0700f", font: { size: 10 } }, grid: { drawOnChartArea: false }, title: { display: true, text: "kt" } } } },
        });

        const tideSets = [{ label: "Sea level (m MSL)", data: (fs.sea_level_height_msl || []).slice(0, n), borderColor: "#0e7490", backgroundColor: "rgba(14,116,144,0.12)", fill: true, tension: 0.35, pointRadius: 0, borderWidth: 2 }];
        if (fs.harmonic_tide_m && fs.harmonic_tide_m.length) {
            tideSets.push({ label: "Harmonic tide (pyTMD)", data: fs.harmonic_tide_m.slice(0, n), borderColor: "#0b1f3a", borderDash: [5, 4], pointRadius: 0, borderWidth: 1.5, tension: 0.35 });
        }
        charts.tide = new Chart($("#chartTide"), {
            type: "line",
            data: { labels, datasets: tideSets },
            options: { responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false }, plugins: { legend }, scales: { x: axis, y: axis } },
        });

        const cs = d.diagnostics && d.diagnostics.comparison_series;
        if (cs && cs.labels) {
            charts.chl = new Chart($("#chartChl"), {
                type: "bar",
                data: {
                    labels: cs.labels,
                    datasets: [
                        { label: "Monthly baseline", data: cs.baseline_chl_mg_m3, backgroundColor: "rgba(23,115,74,0.45)", borderRadius: 2 },
                        { label: "Current observation", data: cs.labels.map((_, i) => (i === cs.labels.length - 1 ? cs.current_chl_point : null)), backgroundColor: "#e0700f", borderRadius: 2 },
                    ],
                },
                options: { responsive: true, maintainAspectRatio: false, plugins: { legend }, scales: { x: axis, y: axis } },
            });
        }
    }

    ORCA.views.lab = { init, show };
})();
