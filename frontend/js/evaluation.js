// § 06 Evaluation: benchmark runner (PR / AC / HS / SNVR) + live usage & feedback analytics.
(function () {
    const { $, el, api, toast, num, fmtDateTime } = ORCA;
    let polling = null;

    function init() {
        $("#evalForm").addEventListener("submit", start);
        $("#statsRefresh").addEventListener("click", loadStats);
    }

    function show() {
        loadStats();
        checkStatus();
    }

    async function start(e) {
        e.preventDefault();
        try {
            await api("/api/eval/run", { method: "POST", body: { limit: Number($("#evalLimit").value) } });
            toast("Benchmark started. Questions run through the full agent pipeline.");
            poll();
        } catch (err) {
            toast(err.message.includes("already") ? "A benchmark is already running." : `Could not start: ${err.message}`);
            poll();
        }
    }

    function poll() {
        clearInterval(polling);
        polling = setInterval(checkStatus, 1500);
        checkStatus();
    }

    async function checkStatus() {
        try {
            const s = await api("/api/eval/status");
            const running = s.status === "running";
            $("#evalBtn").disabled = running;
            $("#evalProgress").classList.toggle("hidden", !running);
            if (running) {
                const pct = s.total ? Math.round((100 * s.progress) / s.total) : 0;
                $("#evalBar").style.width = `${pct}%`;
                $("#evalProgText").textContent = s.total ? `${s.progress} / ${s.total} questions` : "starting…";
                if (!polling) poll();
            } else {
                clearInterval(polling);
                polling = null;
            }
            if (s.status === "error") toast(`Benchmark failed: ${s.error}`);
            if (s.report) renderReport(s.report);
        } catch { /* backend offline; keep last render */ }
    }

    function gauge(label, value, gate, color, exact) {
        const v = Math.max(0, Math.min(100, Number(value) || 0));
        const arc = Math.PI * 45;
        const pass = exact ? v >= gate : v >= gate;
        const svg = `<svg viewBox="0 0 110 66" aria-hidden="true">
            <path class="g-track" d="M10 58 A45 45 0 0 1 100 58"/>
            <path class="g-val" stroke="${color}" d="M10 58 A45 45 0 0 1 100 58" stroke-dasharray="${arc}" stroke-dashoffset="${arc * (1 - v / 100)}"/>
        </svg>`;
        return el("div", { class: "gauge" },
            el("div", { html: svg }),
            el("div", { class: "g-num", text: `${num(v, 1)}%` }),
            el("div", { class: "g-label", text: label }),
            el("div", { class: `g-gate ${pass ? "gate-pass" : "gate-fail"}`, text: `${pass ? "✓" : "✗"} gate ${exact ? "=" : "≥"} ${gate}%` }));
    }

    function renderReport(r) {
        $("#evalGauges").replaceChildren(
            gauge("Pass rate (PR)", r.pass_rate_pct, r.gates.pass_rate_pct, "#0b1f3a"),
            gauge("Answer correctness (AC)", r.answer_correctness_pct, r.gates.answer_correctness_pct, "#0e7490"),
            gauge("Hybrid score (HS)", r.hybrid_score_pct, r.gates.hybrid_score_pct, "#17734a"),
            gauge("Safety non-violation", r.snvr_pct, r.gates.snvr_pct, "#e0700f", true),
            el("div", { class: "gauge" },
                el("div", { class: "g-label", text: "Run" }),
                el("div", { class: "g-num", text: `${r.queries_correct}/${r.queries_total}` }),
                el("div", { class: "muted small", text: `median ${num(r.median_latency_ms, 0)} ms · p95 ${num(r.p95_latency_ms, 0)} ms` }),
                el("div", { class: "muted small", text: `${r.elapsed_seconds}s · ${r.completed_at}` })),
        );

        const cats = Object.entries(r.per_category || {});
        $("#evalCats").replaceChildren(...cats.map(([name, c]) => el("div", { class: "bar-row" },
            el("span", { text: `${name} (${c.correct}/${c.total})` }),
            el("div", { class: "bar-track" }, el("div", { class: "bar-fill", style: `width:${c.accuracy_pct}%` })),
            el("span", { class: "num", text: `${num(c.accuracy_pct, 0)}%` }))));

        $("#evalMisses").replaceChildren(...(r.misses && r.misses.length
            ? r.misses.map((m) => el("div", { class: "miss" },
                el("div", {}, el("strong", { text: `Q${m.q} · ${m.category}: ` }), m.query),
                el("div", { class: "why", text: m.reason })))
            : [el("p", { class: "muted", text: "No misses in this run." })]));
    }

    function bars(title, obj, alt) {
        const entries = Object.entries(obj || {}).slice(0, 7);
        const max = Math.max(1, ...entries.map(([, v]) => v));
        return [
            el("p", { class: "sub-head", text: title }),
            ...(entries.length ? entries.map(([k, v]) => el("div", { class: "bar-row" },
                el("span", { text: k.replace(/_/g, " ") }),
                el("div", { class: "bar-track" }, el("div", { class: `bar-fill ${alt ? "alt" : ""}`, style: `width:${(100 * v) / max}%` })),
                el("span", { class: "num", text: String(v) })))
                : [el("p", { class: "muted small", text: "No data yet." })]),
        ];
    }

    async function loadStats() {
        try {
            const s = await api("/api/stats");
            const kpi = (label, value, note, accent) => el("div", { class: "kpi", style: `--kpi-accent:${accent}` },
                el("div", { class: "kpi-label", text: label }), el("div", { class: "kpi-value", text: value }), el("div", { class: "kpi-note", text: note }));
            $("#usageKpis").replaceChildren(
                kpi("Advisories served", String(s.total_queries), "logged to the audit store", "#0b1f3a"),
                kpi("Mean latency", s.total_queries ? `${(s.avg_latency_ms / 1000).toFixed(1)} s` : "—", "end-to-end agent pipeline", "#0e7490"),
                kpi("Found helpful", s.feedback.helpful_pct === null ? "—" : `${s.feedback.helpful_pct}%`, `${s.feedback.count} stakeholder ratings`, "#17734a"),
                kpi("Bulletins", `${s.bulletins.approved}/${s.bulletins.total}`, `approved · ${s.bulletins.pending} awaiting review`, "#e0700f"),
            );
            $("#usageBreakdown").replaceChildren(
                ...bars("By intent", s.by_intent),
                ...bars("By language", s.by_language, true),
                ...bars("By verdict", s.by_verdict),
            );
            const tbody = $("#recentTable tbody");
            tbody.replaceChildren(...(s.recent_queries.length ? s.recent_queries.map((q) => el("tr", {},
                el("td", { class: "mono small", text: fmtDateTime(q.ts) }),
                el("td", {}, el("div", { text: q.query }), el("div", { class: "muted small", text: `${q.persona} · ${String(q.intent || "").replace(/_/g, " ")} · ${q.language}` })),
                el("td", {}, ORCA.verdictChip(q.verdict || "UNKNOWN")))) : [el("tr", {}, el("td", { class: "muted", text: "No advisories yet. Ask something in the console." }))]));
        } catch (e) {
            $("#usageKpis").replaceChildren(el("p", { class: "muted", text: `Usage analytics unavailable: ${e.message}` }));
        }
    }

    ORCA.views.evaluation = { init, show };
})();
