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

  async function api(url) {
    const res = await fetch(url);
    if (!res.ok) throw new Error(url + " -> " + res.status);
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
      fill("tbl-documents", rows, [r => r.folder, r => r.doc_type, r => r.title, r => r.ai_status]);
    }
  }

  loadTab("dashboard");
});
