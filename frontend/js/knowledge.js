// § 05 Knowledge base search + layered knowledge-graph diagram.
(function () {
    const { $, el, api, toast, escapeHTML } = ORCA;
    const SVG = "http://www.w3.org/2000/svg";
    let graph = null;
    let docs = [];
    let activeCat = null;

    function init() {
        $("#kgIntent").addEventListener("change", highlight);
        $("#kbForm").addEventListener("submit", (e) => { e.preventDefault(); search(); });
        $("#kbQuery").addEventListener("search", () => { if (!$("#kbQuery").value) renderDocs(); });
    }

    async function show() {
        if (!graph) {
            try {
                graph = await api("/api/kg/graph");
                drawGraph();
                highlight();
            } catch (e) {
                $("#kgWrap").replaceChildren(el("p", { class: "muted pad", text: `Graph unavailable: ${e.message}` }));
            }
        }
        if (!docs.length) {
            try {
                const kb = await api("/api/kb");
                docs = kb.documents;
                renderCats(kb.categories);
                renderDocs();
            } catch (e) {
                toast(`Knowledge base unavailable: ${e.message}`);
            }
        }
    }

    // ------------------------------------------------------------ graph
    function svg(tag, attrs) {
        const n = document.createElementNS(SVG, tag);
        for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
        return n;
    }

    function layout() {
        const ids = graph.nodes.map((n) => n.id);
        const succ = Object.fromEntries(ids.map((i) => [i, []]));
        const pred = Object.fromEntries(ids.map((i) => [i, []]));
        graph.links.forEach((l) => { succ[l.source].push(l.target); pred[l.target].push(l.source); });

        // Longest-path layering from sources.
        const layer = {};
        const visit = (id) => {
            if (layer[id] !== undefined) return layer[id];
            layer[id] = pred[id].length ? Math.max(...pred[id].map(visit)) + 1 : 0;
            return layer[id];
        };
        ids.forEach(visit);
        // Pull pure sources next to their first consumer to keep edges short.
        ids.filter((id) => !pred[id].length && succ[id].length).forEach((id) => {
            layer[id] = Math.min(...succ[id].map((s) => layer[s])) - 1;
        });

        const byLayer = {};
        ids.forEach((id) => { (byLayer[layer[id]] = byLayer[layer[id]] || []).push(id); });
        // Order within a layer by mean position of predecessors (one barycentre sweep).
        const pos = {};
        Object.keys(byLayer).map(Number).sort((a, b) => a - b).forEach((L) => {
            const list = byLayer[L];
            list.sort((a, b) => bary(a) - bary(b));
            list.forEach((id, i) => { pos[id] = i; });
            function bary(id) {
                const p = pred[id].filter((x) => pos[x] !== undefined);
                return p.length ? p.reduce((s, x) => s + pos[x], 0) / p.length : pos[id] ?? 0;
            }
        });
        return { layer, byLayer };
    }

    function drawGraph() {
        const { byLayer } = layout();
        const W = 172, H = 28, GX = 64, GY = 12, PAD = 20;
        const layers = Object.keys(byLayer).map(Number).sort((a, b) => a - b);
        const maxRows = Math.max(...layers.map((L) => byLayer[L].length));
        const width = PAD * 2 + layers.length * W + (layers.length - 1) * GX;
        const height = PAD * 2 + maxRows * H + (maxRows - 1) * GY;
        const xy = {};
        layers.forEach((L, li) => {
            const col = byLayer[L];
            const colH = col.length * H + (col.length - 1) * GY;
            const top = PAD + (height - PAD * 2 - colH) / 2;
            col.forEach((id, i) => { xy[id] = { x: PAD + li * (W + GX), y: top + i * (H + GY) }; });
        });

        const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, width, height, role: "img", "aria-label": "Marine modelling knowledge graph" });
        const defs = svg("defs", {});
        const marker = svg("marker", { id: "arrow", viewBox: "0 0 8 8", refX: "7", refY: "4", markerWidth: "7", markerHeight: "7", orient: "auto-start-reverse" });
        marker.append(svg("path", { d: "M0,0 L8,4 L0,8 z", fill: "#8a94a3" }));
        defs.append(marker);
        root.append(defs);

        const edgeLayer = svg("g", {});
        graph.links.forEach((l) => {
            const a = xy[l.source], b = xy[l.target];
            const x1 = a.x + W, y1 = a.y + H / 2, x2 = b.x - 2, y2 = b.y + H / 2;
            const mx = (x1 + x2) / 2;
            const p = svg("path", { d: `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`, class: "kg-edge", "marker-end": "url(#arrow)" });
            p.dataset.s = l.source;
            p.dataset.t = l.target;
            edgeLayer.append(p);
        });
        root.append(edgeLayer);

        const styles = {
            IO_Data: { fill: "#e6eef7", stroke: "#3a5f8f", text: "#0b1f3a" },
            Functional_Operator: { fill: "#fde9d4", stroke: "#c26310", text: "#5b2c00" },
            Derived_Data: { fill: "#e3f1e8", stroke: "#2d7a52", text: "#0f3b25" },
            Target_Output: { fill: "#0b1f3a", stroke: "#0b1f3a", text: "#ffffff" },
        };
        graph.nodes.forEach((n) => {
            const { x, y } = xy[n.id];
            const st = styles[n.type] || styles.IO_Data;
            const g = svg("g", { class: "kg-node", transform: `translate(${x},${y})`, tabindex: "0" });
            g.dataset.id = n.id;
            g.append(svg("rect", { width: W, height: H, fill: st.fill, stroke: st.stroke, rx: n.type === "Functional_Operator" ? 14 : 3 }));
            const label = n.label.length > 26 ? `${n.label.slice(0, 25)}…` : n.label;
            const t = svg("text", { x: W / 2, y: H / 2 + 3.6, "text-anchor": "middle", fill: st.text });
            t.textContent = label;
            const title = svg("title", {});
            const params = n.params && Object.keys(n.params).length ? `\nParameters: ${JSON.stringify(n.params)}` : "";
            title.textContent = `${n.label} (${n.type.replace("_", " ")})\n${n.desc}${params}`;
            g.append(title, t);
            root.append(g);
        });
        $("#kgWrap").replaceChildren(root);
    }

    async function highlight() {
        const intent = $("#kgIntent").value;
        const nodes = document.querySelectorAll(".kg-node");
        const edges = document.querySelectorAll(".kg-edge");
        if (!intent) {
            nodes.forEach((n) => n.classList.remove("dim"));
            edges.forEach((e) => e.classList.remove("dim", "hot"));
            $("#kgPlan").textContent = `${graph ? graph.nodes.length : 0} nodes · ${graph ? graph.links.length : 0} edges`;
            return;
        }
        try {
            const sub = await api(`/api/kg/subgraph?intent=${encodeURIComponent(intent)}`);
            const keep = new Set(sub.nodes.map((n) => n.id));
            nodes.forEach((n) => n.classList.toggle("dim", !keep.has(n.dataset.id)));
            edges.forEach((e) => {
                const on = keep.has(e.dataset.s) && keep.has(e.dataset.t);
                e.classList.toggle("dim", !on);
                e.classList.toggle("hot", on);
            });
            $("#kgPlan").textContent = `Plan: ${sub.execution_plan.join(" → ")}`;
        } catch (e) {
            toast(`Could not load the plan: ${e.message}`);
        }
    }

    // ------------------------------------------------------------ knowledge base
    function renderCats(cats) {
        const box = $("#kbCats");
        const btn = (label, value) => el("button", {
            type: "button", class: activeCat === value ? "on" : "", text: label,
            onclick: () => { activeCat = value; renderCats(cats); $("#kbQuery").value ? search() : renderDocs(); },
        });
        box.replaceChildren(btn("All", null), ...cats.map((c) => btn(c, c)));
    }

    function renderDocs() {
        const list = docs.filter((d) => !activeCat || d.category === activeCat);
        $("#kbResults").replaceChildren(...list.map((d) => item(d)));
    }

    async function search() {
        const q = $("#kbQuery").value.trim();
        if (q.length < 2) { renderDocs(); return; }
        try {
            const res = await api(`/api/kb/search?q=${encodeURIComponent(q)}&k=8`);
            const hits = res.results.filter((r) => !activeCat || r.category === activeCat);
            if (!hits.length) {
                $("#kbResults").replaceChildren(el("li", { class: "muted", text: "No passage matches this query. The assistant would answer that it has no data on it." }));
                return;
            }
            $("#kbResults").replaceChildren(...hits.map((r, i) => item(r, q, i + 1)));
        } catch (e) {
            toast(`Search failed: ${e.message}`);
        }
    }

    function item(d, q, rank) {
        const terms = q ? q.toLowerCase().split(/\W+/).filter((t) => t.length > 3) : [];
        let html = escapeHTML(d.text);
        terms.forEach((t) => {
            const safe = t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
            html = html.replace(new RegExp(`\\b(${safe}\\w*)`, "gi"), "<mark>$1</mark>");
        });
        return el("li", {},
            el("div", { class: "kb-meta" },
                rank ? el("span", { class: "cite", text: `#${rank}` }) : null,
                el("span", { class: "tag", text: d.category }),
                el("span", { text: d.source }),
                d.score !== undefined ? el("span", { text: `RRF ${d.score} · BM25 ${d.bm25} · cos ${d.cosine}` }) : null),
            el("h3", { text: d.title }),
            el("p", { html }));
    }

    ORCA.views.knowledge = { init, show };
})();
