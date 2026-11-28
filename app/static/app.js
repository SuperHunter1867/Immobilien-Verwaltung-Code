document.addEventListener("DOMContentLoaded", () => {
  const tabs = document.querySelectorAll("nav button");
  const sections = document.querySelectorAll("main section.tab");

  tabs.forEach(btn => {
    btn.addEventListener("click", () => {
      tabs.forEach(b => b.classList.remove("active"));
      sections.forEach(s => s.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
      loadTab(btn.dataset.tab);
    });
  });

  async function api(url, options) {
    const res = await fetch(url, options);
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const err = await res.json();
        detail = err.detail || detail;
      } catch (e) {}
      throw new Error(detail);
    }
    return res.json();
  }

  function fill(tableId, rows, renderers) {
    const tbody = document.querySelector("#" + tableId + " tbody");
    tbody.innerHTML = "";
    rows.forEach(r => {
      const tr = document.createElement("tr");
      renderers.forEach(render => {
        const td = document.createElement("td");
        td.textContent = render(r);
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
  }

  const eur = v => new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" }).format(v);

  async function loadTab(name) {
    if (name === "dashboard") {
      const d = await api("/api/dashboard");
      const box = document.querySelector("#dash-cards");
      box.innerHTML = "";
      [
        ["Objekte", d.properties],
        ["Einheiten", d.units],
        ["Einheiten vermietet", d.units_leased + " / " + d.units_total],
        ["Aktive Verträge", d.active_leases],
        ["Monatliche Miete", eur(d.monthly_rent)],
        ["Dokumente (KI-Entwurf)", d.open_documents]
      ].forEach(([label, value]) => {
        const card = document.createElement("div");
        card.className = "card";
        card.innerHTML = "<h3></h3><p></p>";
        card.querySelector("h3").textContent = label;
        card.querySelector("p").textContent = value;
        box.appendChild(card);
      });
    } else if (name === "ai") {
      refreshAiStatus();
    } else if (name === "properties") {
      const rows = await api("/api/properties");
      fill("tbl-properties", rows, [r => r.code, r => r.name, r => r.address, r => r.city, r => r.purchase_date]);
    } else if (name === "units") {
      const rows = await api("/api/units");
      fill("tbl-units", rows, [r => r.code, r => r.label, r => r.property_id, r => r.area_m2, r => r.status]);
    } else if (name === "tenants") {
      const rows = await api("/api/tenants");
      fill("tbl-tenants", rows, [r => r.name, r => r.email, r => r.phone, r => r.iban]);
    } else if (name === "leases") {
      const rows = await api("/api/leases");
      fill("tbl-leases", rows, [r => r.code, r => r.unit_code, r => r.tenant_name, r => r.start_date, r => r.end_date, r => eur(r.rent_net), r => eur(r.rent_nk), r => r.status]);
    } else if (name === "documents") {
      const rows = await api("/api/documents");
      fill("tbl-documents", rows, [r => r.folder, r => r.doc_type, r => r.title, r => r.creditor, r => r.amount == null ? "" : eur(r.amount), r => r.doc_date, r => r.ai_status]);
    }
  }

  // ---------------------------------------------------------------- KI-Eingang
  const FOLDERS = [
    ["00", "00 – Buchhaltung (Dashboard)"],
    ["01", "01 – Urkunden"],
    ["02", "02 – Objektdokumentation"],
    ["03", "03 – Mietunterlagen, Vorlagen & Formulare"],
    ["04", "04 – Ausschreibungen"],
    ["05", "05 – Mietverhältnisse / Mietakten"],
    ["06", "06 – Rechnungen"],
    ["07", "07 – Versicherungen"],
    ["08", "08 – Investmentdepot"]
  ];

  const folderSelect = document.getElementById("f-folder");
  FOLDERS.forEach(([code, label]) => {
    const opt = document.createElement("option");
    opt.value = code;
    opt.textContent = label;
    folderSelect.appendChild(opt);
  });

  const aiMessage = document.getElementById("ai-message");
  const aiForm = document.getElementById("ai-form");
  let currentDocId = null;

  function setMsg(text, isError) {
    aiMessage.textContent = text || "";
    aiMessage.classList.toggle("error", !!isError);
  }

  async function refreshAiStatus() {
    const el = document.getElementById("ai-status");
    el.textContent = "Prüfe Ollama-Status ...";
    try {
      const s = await api("/api/ai/status");
      const v = s.ollama_version ? " – Ollama v" + s.ollama_version : "";
      if (!s.ollama_running) {
        el.textContent = "❌ Ollama läuft nicht" + v + ". Ollama starten (Startmenü) und Modell laden: ollama pull " + s.model;
      } else if (!s.model_available) {
        el.textContent = "⚠ Ollama läuft" + v + ", aber Modell fehlt. In der Eingabeaufforderung ausführen: ollama pull " + s.model;
      } else {
        el.textContent = "✅ Ollama bereit" + v + " (Modell: " + s.model + ") – alles läuft lokal auf diesem Rechner.";
      }
    } catch (e) {
      el.textContent = "Status konnte nicht geprüft werden: " + e.message;
    }
  }

  document.getElementById("ai-extract-btn").addEventListener("click", async () => {
    const input = document.getElementById("ai-file");
    setMsg("");
    aiForm.classList.add("hidden");
    if (!input.files.length) {
      setMsg("Bitte zuerst eine Datei auswählen.", true);
      return;
    }
    const btn = document.getElementById("ai-extract-btn");
    btn.disabled = true;
    btn.textContent = "KI liest aus ... (beim ersten Mal kann es einige Minuten dauern)";
    try {
      const fd = new FormData();
      fd.append("file", input.files[0]);
      const p = await api("/api/ai/extract", { method: "POST", body: fd });
      currentDocId = p.id;
      folderSelect.value = p.folder;
      document.getElementById("f-doc_type").value = p.doc_type || "";
      document.getElementById("f-title").value = p.title || "";
      document.getElementById("f-creditor").value = p.creditor || "";
      document.getElementById("f-amount").value = p.amount == null ? "" : p.amount;
      document.getElementById("f-doc_date").value = p.doc_date || "";
      document.getElementById("f-preview").textContent = p.preview || "";
      aiForm.classList.remove("hidden");
      setMsg("Vorschlag bereit. Bitte prüfen und unten bestätigen.");
    } catch (e) {
      setMsg("Fehler: " + e.message, true);
    } finally {
      btn.disabled = false;
      btn.textContent = "Auslesen & vorbefüllen";
    }
  });

  document.getElementById("ai-approve").addEventListener("click", async () => {
    if (!currentDocId) return;
    try {
      await api("/api/documents/" + currentDocId + "/approve", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          folder: folderSelect.value,
          doc_type: document.getElementById("f-doc_type").value,
          title: document.getElementById("f-title").value,
          creditor: document.getElementById("f-creditor").value || null,
          amount: document.getElementById("f-amount").value === "" ? null : parseFloat(document.getElementById("f-amount").value),
          doc_date: document.getElementById("f-doc_date").value || null
        })
      });
      setMsg("✔ Dokument wurde eingepflegt.");
      aiForm.classList.add("hidden");
      document.getElementById("ai-file").value = "";
    } catch (e) {
      setMsg("Fehler beim Einpflegen: " + e.message, true);
    }
  });

  document.getElementById("ai-reject").addEventListener("click", async () => {
    if (!currentDocId) return;
    try {
      await api("/api/documents/" + currentDocId + "/reject", { method: "PATCH" });
      setMsg("Dokument wurde verworfen.");
      aiForm.classList.add("hidden");
      document.getElementById("ai-file").value = "";
    } catch (e) {
      setMsg("Fehler beim Verwerfen: " + e.message, true);
    }
  });

  loadTab("dashboard");
});
