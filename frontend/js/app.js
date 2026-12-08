// ORCA shell: routing, header status, accessibility controls.
(function () {
    const { $, $$, api, state, setState, store } = ORCA;
    const VIEWS = ["ops", "board", "console", "bulletins", "lab", "knowledge", "evaluation"];
    const initialised = new Set();

    function route() {
        const hash = window.location.hash.replace(/^#\/?/, "");
        const [name, query] = hash.split("?");
        const view = VIEWS.includes(name) ? name : "ops";
        const params = new URLSearchParams(query || "");

        document.body.dataset.view = view;
        VIEWS.forEach((v) => { $(`#view-${v}`).hidden = v !== view; });
        $$(".primary-nav a").forEach((a) => {
            const on = a.dataset.nav === view;
            a.classList.toggle("active", on);
            if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
        });

        const mod = ORCA.views[view];
        if (mod) {
            if (!initialised.has(view)) { initialised.add(view); mod.init && mod.init(); }
            mod.show && mod.show(params);
        }
    }

    function startClock() {
        const tick = () => { $("#clockIST").textContent = ORCA.fmtTime(); };
        tick();
        setInterval(tick, 15000);
    }

    async function loadHealth() {
        try {
            const h = await api("/api/health");
            state.health = h;
            const llm = $("#llmStatus");
            llm.textContent = h.llm_enabled ? `LLM · ${h.llm_model}` : "Rulebook + RAG";
            llm.className = `mono status-value ${h.llm_enabled ? "ok" : ""}`;
            llm.title = h.llm_enabled
                ? "Grounded LLM narrative and translation are enabled"
                : "No LLM key configured: deterministic rulebook, templates and extractive RAG answers";
            const tiers = [h.tier2.copernicus && "Copernicus", h.tier2.fes_tide_atlas && "FES tides", h.tier3.mosdac && "MOSDAC"].filter(Boolean);
            const feed = $("#feedStatus");
            feed.textContent = tiers.length ? `Tier 1 + ${tiers.join(", ")}` : "Tier 1 open";
            feed.className = "mono status-value ok";
        } catch {
            $("#feedStatus").textContent = "Offline";
            $("#feedStatus").className = "mono status-value warn";
            $("#llmStatus").textContent = "Backend unreachable";
        }
    }

    async function loadRegions() {
        try {
            state.regions = await api("/api/regions");
            store.set("regions", state.regions);
        } catch {
            state.regions = store.get("regions", []);
        }
        if (!state.regions.find((r) => r.id === state.region) && state.regions[0]) setState({ region: state.regions[0].id });
    }

    function initAccessibility() {
        const fontPref = store.get("font", "0");
        document.documentElement.dataset.font = fontPref;
        $$(".text-size button").forEach((b) => b.addEventListener("click", () => {
            document.documentElement.dataset.font = b.dataset.font;
            store.set("font", b.dataset.font);
        }));
        const hc = store.get("hc", false);
        document.body.classList.toggle("hc", hc);
        $("#contrastBtn").setAttribute("aria-pressed", String(hc));
        $("#contrastBtn").addEventListener("click", () => {
            const on = !document.body.classList.contains("hc");
            document.body.classList.toggle("hc", on);
            $("#contrastBtn").setAttribute("aria-pressed", String(on));
            store.set("hc", on);
        });
        const lang = $("#languageSelect");
        lang.value = state.language;
        lang.addEventListener("change", () => setState({ language: lang.value }));
    }

    function registerSW() {
        if ("serviceWorker" in navigator && window.location.protocol.startsWith("http")) {
            navigator.serviceWorker.register("sw.js").catch(() => {});
        }
    }

    document.addEventListener("DOMContentLoaded", async () => {
        initAccessibility();
        startClock();
        registerSW();
        loadHealth();
        await loadRegions();
        window.addEventListener("hashchange", route);
        route();
    });
})();
