// § 01 National status board.
(function () {
    const { $, el, api, state, num, VERDICT_COLORS, verdictChip, toast } = ORCA;
    let map;
    let markers;
    let loading = false;

    function init() {
        map = ORCA.baseMap("boardMap", { center: [15.5, 81], zoom: 5, minZoom: 4 });
        markers = L.featureGroup().addTo(map);
        $("#boardVessel").value = state.vessel;
        $("#boardVessel").addEventListener("change", () => load(false));
        $("#boardRefresh").addEventListener("click", () => load(true));
    }

    function show() {
        setTimeout(() => map.invalidateSize(), 60);
        if (!ORCA.views.board.loaded) load(false);
    }

    async function load(refresh) {
        if (loading) return;
        loading = true;
        const vessel = $("#boardVessel").value;
        $("#boardRefresh").disabled = true;
        $("#boardStamp").textContent = "assessing…";
        try {
            const data = await api(`/api/overview?vessel_class=${vessel}${refresh ? "&refresh=true" : ""}`);
            ORCA.views.board.loaded = true;
            ORCA.store.set("overview", data);
            render(data);
        } catch (e) {
            const cached = ORCA.store.get("overview", null);
            if (cached) { render(cached); toast("Live assessment failed; showing the last saved board."); }
            else toast(`Could not load the status board: ${e.message}`);
        } finally {
            loading = false;
            $("#boardRefresh").disabled = false;
        }
    }

    function kpi(label, value, note, accent) {
        return el("div", { class: "kpi", style: `--kpi-accent:${accent}` },
            el("div", { class: "kpi-label", text: label }),
            el("div", { class: "kpi-value", text: value }),
            el("div", { class: "kpi-note", text: note }));
    }

    function render(data) {
        const c = data.counts || {};
        const vesselName = $("#boardVessel").selectedOptions[0].textContent.split("·")[1].trim();
        $("#boardKpis").replaceChildren(
            kpi("Sectors safe", `${c.SAFE || 0}/7`, `for ${vesselName}`, VERDICT_COLORS.SAFE),
            kpi("Caution", String(c.CAUTION || 0), "marginal sea state or advisories", VERDICT_COLORS.CAUTION),
            kpi("No-go", String(c["NO-GO"] || 0), "stay in harbour", VERDICT_COLORS["NO-GO"]),
            kpi("Craft exposed", (data.fleet_exposed || 0).toLocaleString("en-IN"), "registered boats in caution / no-go sectors", "#0b1f3a"),
        );
        $("#boardStamp").textContent = `assessed ${new Date(data.generated_ts * 1000).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Kolkata" })} IST`;

        const tbody = $("#boardTable tbody");
        tbody.replaceChildren();
        markers.clearLayers();
        const order = { "NO-GO": 0, CAUTION: 1, SAFE: 2, UNKNOWN: 3 };
        const sectors = [...data.sectors].sort((a, b) => (order[a.verdict] - order[b.verdict]) || a.label.localeCompare(b.label));

        for (const s of sectors) {
            const open = () => { window.location.hash = `#/console?region=${s.region}`; };
            const row = el("tr", { class: "row-link", tabindex: "0", onclick: open, onkeydown: (e) => { if (e.key === "Enter") open(); } },
                el("td", {},
                    el("div", { class: "sector-name", text: s.label }),
                    el("div", { class: "sector-sub", text: s.ok ? `${s.harbor}, ${s.state}` : "Feed error" }),
                    s.top_alert ? el("div", { class: "alert-line", text: `⚠ ${s.top_alert}` }) : null),
                el("td", {}, verdictChip(s.verdict)),
                el("td", { class: "num", text: s.ok ? `${num(s.wave_hs_m, 2)}` : "—" }),
                el("td", { class: "num", text: s.ok ? num(s.wind_kt, 0) : "—" }),
                el("td", { class: "num", text: s.ok ? num(s.sst_c, 1) : "—" }),
                el("td", {}, s.ok ? el("span", { class: `risk-${s.lightning_risk}`, text: s.lightning_risk }) : "—"),
                el("td", { class: "num" }, el("span", { class: "btn-link", text: "Open →" })));
            tbody.append(row);

            if (s.coords) {
                const color = VERDICT_COLORS[s.verdict] || VERDICT_COLORS.UNKNOWN;
                const icon = L.divIcon({
                    className: "",
                    html: `<div class="sector-marker ${s.verdict === "NO-GO" ? "pulse" : ""}" style="background:${color}"></div>`,
                    iconSize: [18, 18], iconAnchor: [9, 9],
                });
                L.marker([s.coords[1], s.coords[0]], { icon, title: s.label })
                    .bindTooltip(`${s.harbor} · ${ORCA.localVerdict(s.verdict)}`, { direction: "top", offset: [0, -8] })
                    .on("click", open)
                    .addTo(markers);
            }
        }
    }

    ORCA.views.board = { init, show, loaded: false };
})();
