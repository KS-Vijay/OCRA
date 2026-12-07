// § 03 Human-in-the-loop authority bulletins.
(function () {
    const { $, el, api, state, toast, renderMarkdown, fmtDateTime, store } = ORCA;
    let bulletins = [];
    let selectedId = null;

    function init() {
        ORCA.fillRegionSelect($("#draftRegion"), state.region);
        $("#draftVessel").value = state.vessel;
        $("#draftForm").addEventListener("submit", draft);
    }

    function show() {
        refresh();
    }

    async function refresh() {
        try {
            bulletins = await api("/api/bulletins");
            renderList();
            if (selectedId) {
                const b = bulletins.find((x) => x.id === selectedId);
                if (b) renderDoc(b);
            }
        } catch (e) {
            toast(`Could not load bulletins: ${e.message}`);
        }
    }

    async function draft(e) {
        e.preventDefault();
        const btn = $("#draftBtn");
        btn.disabled = true;
        btn.textContent = "Drafting…";
        try {
            const b = await api("/api/bulletins/draft", {
                method: "POST",
                body: { region: $("#draftRegion").value, vessel_class: $("#draftVessel").value },
            });
            selectedId = b.id;
            await refresh();
            renderDoc(b);
            toast(`Draft No. ${pad(b.id)} prepared. Review it before approval.`);
        } catch (err) {
            toast(`Drafting failed: ${err.message}`);
        } finally {
            btn.disabled = false;
            btn.textContent = "Draft bulletin";
        }
    }

    const pad = (n) => String(n).padStart(4, "0");

    function renderList() {
        const list = $("#bulletinList");
        $("#bulletinCount").textContent = `${bulletins.length} on file · ${bulletins.filter((b) => b.status === "DRAFT").length} pending`;
        if (!bulletins.length) {
            list.replaceChildren(el("li", { class: "muted pad", text: "No bulletins yet. Draft one for a sector." }));
            return;
        }
        list.replaceChildren(...bulletins.map((b) => {
            const li = el("li", {
                class: `item ${b.id === selectedId ? "selected" : ""}`,
                tabindex: "0",
                role: "button",
                "aria-label": `Bulletin ${pad(b.id)}, ${b.status}`,
            },
            el("div", { class: "b-top" },
                el("span", { class: "b-no", text: `No. ORCA/${pad(b.id)}` }),
                el("span", { class: `b-status ${b.status}`, text: b.status })),
            el("div", { class: "b-title", text: `${b.harbor} · ${b.verdict}` }),
            el("div", { class: "muted small", text: `${fmtDateTime(b.created_ts)} IST · ${b.vessel_class.replace("class_", "Class ").toUpperCase()}` }));
            const open = () => { selectedId = b.id; renderList(); renderDoc(b); };
            li.addEventListener("click", open);
            li.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); open(); } });
            return li;
        }));
    }

    function renderDoc(b) {
        const doc = $("#bulletinDoc");
        const isDraft = b.status === "DRAFT";
        const stampText = isDraft ? "Draft · not issued" : b.status === "APPROVED" ? "Approved" : "Rejected";
        const stampClass = isDraft ? "v-CAUTION" : b.status === "APPROVED" ? "v-SAFE" : "v-NO-GO";

        const letterhead = el("div", { class: "letterhead" },
            el("div", {},
                el("p", { class: "eyebrow", text: "Coastal sea-state advisory bulletin" }),
                el("h2", { text: b.harbor }),
                el("div", { class: "lh-sub", text: `${ORCA.regionLabel(b.region)} · ${b.vessel_class.replace("class_", "Vessel class ").toUpperCase()}` })),
            el("div", { class: "lh-meta" },
                el("div", { text: `No. ORCA/${pad(b.id)}` }),
                el("div", { text: `Prepared ${fmtDateTime(b.created_ts)} IST` }),
                el("div", {}, "Sea state: ", ORCA.verdictChip(b.verdict))));

        const parts = [letterhead, el("span", { class: `stamp paper-stamp ${stampClass}`, text: stampText })];

        if (isDraft) {
            const ta = el("textarea", { id: "bulletinBody", "aria-label": "Bulletin text (editable)" });
            ta.value = b.body;
            parts.push(el("p", { class: "eyebrow", text: "Editable draft text" }), ta);
        } else {
            parts.push(el("div", { class: "paper-body", html: renderMarkdown(b.body) }));
        }

        if (b.alerts && b.alerts.length) {
            parts.push(el("div", { class: "paper-alerts" },
                el("p", { class: "sub-head", text: `Alerts at time of drafting (${b.alerts.length})` }),
                el("ul", {}, ...b.alerts.slice(0, 8).map((a) => el("li", { text: `[${a.severity || "INFO"}] ${a.message}` })))));
        }

        if (isDraft) {
            const officer = el("input", { class: "input", id: "officerName", required: true, minlength: "2", maxlength: "80", placeholder: "Officer name & designation" });
            officer.value = store.get("officer", "");
            const note = el("input", { class: "input", id: "officerNote", maxlength: "500", placeholder: "Note (optional)" });
            const decide = async (decision) => {
                const name = officer.value.trim();
                if (name.length < 2) { officer.focus(); toast("Enter the reviewing officer's name to sign the decision."); return; }
                store.set("officer", name);
                try {
                    const updated = await api(`/api/bulletins/${b.id}/decision`, {
                        method: "POST",
                        body: { decision, officer: name, note: note.value.trim(), body: $("#bulletinBody").value },
                    });
                    toast(decision === "APPROVED" ? `Bulletin ORCA/${pad(b.id)} approved and logged.` : `Bulletin ORCA/${pad(b.id)} rejected and logged.`);
                    await refresh();
                    renderDoc(updated);
                } catch (err) {
                    toast(`Decision not saved: ${err.message}`);
                }
            };
            parts.push(el("div", { class: "decision-bar" },
                el("label", { class: "field" }, el("span", { text: "Reviewing officer" }), officer),
                el("label", { class: "field" }, el("span", { text: "Note" }), note),
                el("button", { type: "button", class: "btn btn-danger", text: "Reject", onclick: () => decide("REJECTED") }),
                el("button", { type: "button", class: "btn btn-safe", text: "Approve & issue", onclick: () => decide("APPROVED") })));
        } else {
            parts.push(el("div", { class: "signoff" },
                el("div", {},
                    el("strong", { text: b.status === "APPROVED" ? "Approved by " : "Rejected by " }), b.officer || "—",
                    el("div", { class: "muted small", text: `${fmtDateTime(b.updated_ts)} IST${b.note ? ` · ${b.note}` : ""}` })),
                el("button", { type: "button", class: "btn btn-ghost", text: "🖨 Print", onclick: () => window.print() })));
        }

        parts.push(el("p", { class: "muted small", style: "margin-top:18px", text: "Advisory decision support prepared by ORCA. Verify against official INCOIS and IMD warnings before broadcast." }));
        doc.replaceChildren(...parts);
    }

    ORCA.views.bulletins = { init, show };
})();
