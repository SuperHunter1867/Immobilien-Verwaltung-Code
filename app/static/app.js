document.addEventListener("DOMContentLoaded", () => {
  const navButtons = document.querySelectorAll(".sidebar nav button");
  const pages = document.querySelectorAll("main section.page");
  const $ = id => document.getElementById(id);

  const eur = v => new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" }).format(v || 0);
  const num = (v, digits = 1) => (v == null ? "–" : new Intl.NumberFormat("de-DE", { maximumFractionDigits: digits }).format(v));

  async function api(url, options) {
    const res = await fetch(url, options);
    if (!res.ok) {
      let detail = res.statusText;
      try { detail = (await res.json()).detail || detail; } catch (e) {}
      throw new Error(detail);
    }
    return res.json();
  }

  function fill(tableId, rows, renderers) {
    const tbody = document.querySelector("#" + tableId + " tbody");
    tbody.innerHTML = "";
    if (!rows.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = renderers.length;
      td.className = "muted";
      td.textContent = "Noch keine Einträge";
      tr.appendChild(td);
      tbody.appendChild(tr);
      return;
    }
    rows.forEach(r => {
      const tr = document.createElement("tr");
      renderers.forEach(render => {
        const td = document.createElement("td");
        const val = render(r);
        if (val instanceof Node) td.appendChild(val);
        else if (typeof val === "object" && val !== null && "text" in val && "cls" in val) {
          const span = document.createElement("span");
          span.className = "badge " + val.cls;
          span.textContent = val.text;
          td.appendChild(span);
        }
        else td.textContent = (val === undefined || val === null || val === "") ? "\u2013" : val;
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
  }

  function badge(text, cls) { return { text, cls }; }
  function statusBadge(s) {
    if (["vermietet", "aktiv", "approved", "gegangen"].includes(s)) return badge(s, "green");
    if (["frei", "draft", "offen"].includes(s)) return badge(s, "blue");
    if (["ruecklaeufig", "rejected", "gekuendigt"].includes(s)) return badge(s, "red");
    return badge(s, "gray");
  }

  // ---------------------------------------------------------------- Navigation
  navButtons.forEach(btn => btn.addEventListener("click", () => showPage(btn.dataset.page)));
  document.addEventListener("click", e => {
    const g = e.target.closest("[data-goto]");
    if (g) showPage(g.dataset.goto);
  });

  function showPage(name) {
    document.body.classList.toggle("start-mode", name === "start");
    navButtons.forEach(b => b.classList.toggle("active", b.dataset.page === name));
    pages.forEach(s => s.classList.toggle("active", s.id === "page-" + name));
    loadPage(name);
  }

  async function loadPage(name) {
    try {
      if (name === "insurances") await loadInsurances();
      else if (name === "audit") await loadProtokoll();
      else if (name === "contacts") await loadContacts();
      if (name === "dashboard") await loadDashboard();
      else if (name === "controlling") await loadControlling();
      else if (name === "objects") await loadObjects();
      else if (name === "rooms") await loadRooms();
      else if (name === "depot") await loadDepot();
      else if (name === "tenants") { await loadTenants(); await loadLeases(); }
      else if (name === "leases") await loadLeases();
      else if (name === "tasks") await loadTasks();
      else if (name === "ai") { await refreshAiStatus(); await loadInboxWarning(); await fillAiPropertySelect(); }
      else if (name === "start") {}
      else if (name === "costs") await loadCosts();
      else if (name === "nk") { await calcNk(); await loadNkStatus(); }
      else if (name === "documents") await loadDocuments();
      else if (name === "settings") await loadSettings();
      else if (name === "steuer") await loadSteuer();
    } catch (e) { console.error(e); }
  }

  // ---------------------------------------------------------------- Startseite & Uhr
  const START_BIG = [
    ["ai", "Posteingang", "Unterlagen einwerfen \u2013 die KI liest, du gibst frei"],
    ["dashboard", "Dashboard", "Zahlen, Cashflow und Fristen"],
    ["contacts", "Kontakte", "Handwerker, Behörden, Notare"],
  ];
  function renderStart() {
    const h = new Date().getHours();
    const gruss = h < 11 ? "Guten Morgen" : h < 18 ? "Guten Tag" : "Guten Abend";
    $("start-greeting").textContent = gruss + ", Dominik.";
    const t = $("start-tiles"); t.innerHTML = "";
    START_BIG.forEach(([page, title, desc]) => {
      const b = document.createElement("button");
      b.className = "tile big"; b.dataset.goto = page;
      b.innerHTML = "<span class='tile-title'></span>";
      b.querySelector(".tile-title").textContent = title;
      t.appendChild(b);
    });
    const more = document.createElement("div");
    more.className = "start-more";
    more.innerHTML = "<label>Weitere Bereiche</label>";
    const sel = document.createElement("select");
    sel.innerHTML = '<option value="">\u2013 bitte w\u00e4hlen \u2013</option>' +
      [["objects", "Immobilienbestand"], ["tenants", "Mieter"], ["costs", "Rechnungen"],
       ["nk", "Nebenkosten"], ["insurances", "Versicherungen"], ["depot", "Depot"],
       ["controlling", "Controlling"], ["tasks", "Aufgaben"], ["documents", "Dokumente"],
       ["audit", "Protokoll"], ["settings", "Einstellungen"]]
      .map(([v, l]) => `<option value="${v}">${l}</option>`).join("");
    sel.addEventListener("change", () => { if (sel.value) showPage(sel.value); });
    more.appendChild(sel);
    t.appendChild(more);
  }
  renderStart();

  function tickClock() {
    const now = new Date();
    $("clock-date").textContent = now.toLocaleDateString("de-DE", { weekday: "long", year: "numeric", month: "long", day: "numeric" });
    $("clock-time").textContent = now.toLocaleTimeString("de-DE") + " Uhr";
  }
  tickClock();
  setInterval(tickClock, 1000);

  // ---------------------------------------------------------------- Dashboard
  (function fillDashYears() {
    const sel = $("dash-year");
    for (let y = new Date().getFullYear(); y >= 2022; y--) {
      const o = document.createElement("option"); o.value = y; o.textContent = y;
      sel.appendChild(o);
    }
    sel.addEventListener("change", loadDashboard);
  })();

  async function loadDashboard() {
    const d = await api("/api/dashboard?year=" + encodeURIComponent($("dash-year").value));
    $("dash-year-label") && ($("dash-year-label").textContent = "Jahr " + d.year);
    $("dash-chart-year").textContent = d.year;
    const box = $("dash-kpis");
    box.innerHTML = "";
    const net = d.payments_year - d.costs_year;
    const occupancy = d.units_total ? Math.round(d.units_leased / d.units_total * 100) : 0;
    [
      ["Mieteingänge " + d.year, eur(d.payments_year), ""],
      ["Kosten " + d.year, eur(d.costs_year), ""],
      ["Netto-Cashflow", eur(net), net >= 0 ? "pos" : "neg"],
      ["Auslastung", occupancy + " %", ""],
      ["Aktive Verträge", d.active_leases, ""],
      ["Monatliche Miete (Soll)", eur(d.monthly_rent), ""],
      ["Objekte / Einheiten", d.properties + " / " + d.units, ""],
      ["Offene Vorschläge (Posteingang)", d.open_documents, ""]
    ].forEach(([label, value, cls]) => {
      const card = document.createElement("div");
      card.className = "card";
      if (label.startsWith("Offene Vorsch")) {
        card.classList.add("clickable");
        card.title = "Klicken: zur\u00fcckgestellte Belege bearbeiten";
        card.addEventListener("click", () => showPage("documents"));
      }
      card.innerHTML = "<h3></h3><p class='" + cls + "'></p>";
      card.querySelector("h3").textContent = label;
      card.querySelector("p").textContent = value;
      box.appendChild(card);
    });

    renderCashflowChart(d.chart);

    const ul = $("dash-tasks");
    ul.innerHTML = "";
    (d.tasks || []).forEach(t => {
      const li = document.createElement("li");
      li.innerHTML = "<span class='title'></span><span class='due'></span>";
      li.querySelector(".title").textContent = t.title;
      li.querySelector(".due").textContent = t.due_date ? "fällig " + t.due_date : "";
      ul.appendChild(li);
    });
    if (!(d.tasks || []).length) ul.innerHTML = "<li><span class='muted'>Keine offenen Aufgaben</span></li>";

    const rul = $("dash-reminders"); rul.innerHTML = "";
    try {
      const rem = await api("/api/reminders");
      rem.forEach(r => {
        const li = document.createElement("li");
        if (r.overdue) li.classList.add("overdue");
        li.innerHTML = "<span class='title'></span><span class='due'></span>";
        li.querySelector(".title").textContent = r.title;
        li.querySelector(".due").textContent = "bis " + r.due;
        rul.appendChild(li);
      });
      if (!rem.length) rul.innerHTML = "<li><span class='muted'>Keine offenen Fristen \u2013 alles im Lot.</span></li>";
    } catch (e) { rul.innerHTML = "<li><span class='muted'>Erinnerungen nicht ladbar: " + e.message + "</span></li>"; }
  }

  function renderCashflowChart(chart) {
    const W = 640, H = 240, P = 34;
    const max = Math.max(1, ...chart.map(c => Math.max(c.payments, c.costs)));
    const bw = (W - 2 * P) / 12;
    let svg = `<svg class="chart-svg" viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg">`;
    for (let g = 0; g <= 4; g++) {
      const y = H - P - g * (H - 2 * P) / 4;
      svg += `<line x1="${P}" y1="${y}" x2="${W - P}" y2="${y}" stroke="#e3e8ee"/>`;
      svg += `<text x="${P - 6}" y="${y + 4}" font-size="10" fill="#5a6b7b" text-anchor="end">${Math.round(max * g / 4)}</text>`;
    }
    chart.forEach((c, i) => {
      const x = P + i * bw;
      const ph = (H - 2 * P) * (c.payments / max);
      const ch = (H - 2 * P) * (c.costs / max);
      svg += `<rect x="${x + bw * 0.12}" y="${H - P - ph}" width="${bw * 0.34}" height="${ph}" rx="3" fill="#2e7d32"><title>Mieteingänge: ${eur(c.payments)}</title></rect>`;
      svg += `<rect x="${x + bw * 0.54}" y="${H - P - ch}" width="${bw * 0.34}" height="${ch}" rx="3" fill="#b3261e"><title>Kosten: ${eur(c.costs)}</title></rect>`;
      svg += `<text x="${x + bw / 2}" y="${H - 12}" font-size="10" fill="#5a6b7b" text-anchor="middle">${"JFMAMJJASOND"[i]}</text>`;
    });
    svg += "</svg>";
    $("dash-chart").innerHTML = svg;
  }

  // ---------------------------------------------------------------- Controlling
  const currentYear = new Date().getFullYear();
  function fillYearSelect(sel, withAll) {
    sel.innerHTML = "";
    for (let y = currentYear + 1; y >= 2022; y--) {
      const o = document.createElement("option");
      o.value = y; o.textContent = y;
      sel.appendChild(o);
    }
    if (withAll) {
      const o = document.createElement("option");
      o.value = ""; o.textContent = "Gesamter Zeitraum";
      sel.prepend(o);
    }
  }
  fillYearSelect($("ctrl-year"));
  fillYearSelect($("cost-year"), true);

  async function loadControlling() {
    const data = await api("/api/controlling?year=" + $("ctrl-year").value);
    fill("tbl-controlling", data.properties, [
      r => r.code + " · " + r.name,
      r => eur(r.monthly_rent),
      r => eur(r.annual_rent),
      r => eur(r.costs_year),
      r => ({ text: eur(r.net_cashflow), cls: r.net_cashflow >= 0 ? "pos" : "neg" }),
      r => r.yield_percent == null ? "–" : num(r.yield_percent, 2) + " %",
      r => r.occupancy_percent == null ? "–" : num(r.occupancy_percent, 0) + " %",
      r => r.rent_per_m2 == null ? "–" : eur(r.rent_per_m2),
      r => r.costs_per_m2 == null ? "–" : eur(r.costs_per_m2)
    ]);
  }
  $("ctrl-year").addEventListener("change", loadControlling);

  // ---------------------------------------------------------------- Objekte & Einheiten
  let cachedProperties = [], cachedUnits = [];

  async function loadObjects() {
    cachedProperties = await api("/api/properties");
    cachedUnits = await api("/api/units");
    const leases = await api("/api/leases");
    const unitById = Object.fromEntries(cachedUnits.map(u => [u.id, u]));
    const activeByProp = {};
    leases.filter(l => l.status === "aktiv").forEach(l => {
      const u = unitById[l.unit_id];
      if (u) activeByProp[u.property_id] = (activeByProp[u.property_id] || 0) + (l.rent_net || 0) + (l.rent_nk || 0);
    });
    const leasedByProp = {};
    cachedUnits.forEach(u => { if (u.status === "vermietet") leasedByProp[u.property_id] = true; });
    const adresse = r => [r.address, [r.plz, r.city].filter(Boolean).join(" ")].filter(Boolean).join(", ") || "\u2013";
    document.querySelectorAll(".doc-hover-menu").forEach(m => m.remove());
    fill("tbl-properties", cachedProperties, [
      r => {
        const span = document.createElement("span");
        span.className = "code-badge";
        span.textContent = r.code;
        span.title = adresse(r);
        return span;
      },
      r => {
        const d = document.createElement("div");
        const l1 = document.createElement("div");
        l1.textContent = r.address || "\u2013";
        const l2 = document.createElement("div");
        l2.className = "muted small";
        l2.textContent = [r.plz, r.city].filter(Boolean).join(" ");
        d.append(l1, l2);
        return d;
      },
      r => {
        if (r.mieter_id) {
          const b = document.createElement("span");
          b.className = "badge green status-link";
          b.style.cursor = "pointer";
          b.textContent = "vermietet";
          b.title = "Mieter: " + (r.mieter_name || "") + (r.mieter_name2 ? " + " + r.mieter_name2 : "")
            + " \u2013 anklicken f\u00fcr Details";
          b.addEventListener("click", ev => {
            ev.stopPropagation();
            statusPopup(r);
          });
          return b;
        }
        return badge("Leerstand", "red");
      },
      r => r.purchase_date ? fmtDatum(r.purchase_date) : "\u2013",
      r => {
        if (!r.finanzierung) {
          const span = document.createElement("span");
          span.className = "muted small";
          span.textContent = "\u2013";
          return span;
        }
        return r.finanzierung === "kredit" ? badge("Fremdfinanziert", "blue") : badge("Eigenfinanziert", "yellow");
      },
      r => {
        if (r.notar_doc_id) {
          const b = document.createElement("button");
          b.className = "btn secondary"; b.style.padding = "4px 10px";
          b.textContent = "\u{1F4DC} \u00d6ffnen";
          b.title = r.notar_title || "";
          b.addEventListener("click", async ev => {
            ev.stopPropagation();
            try { await api("/api/documents/" + r.notar_doc_id + "/open", { method: "POST" }); }
            catch (e) { alert("Fehler: " + e.message); }
          });
          return b;
        }
        const span = document.createElement("span");
        span.className = "muted small";
        span.textContent = "Noch ablegen";
        return span;
      },
      r => {
        if (r.sonstige && r.sonstige.length) {
          const wrap = document.createElement("div");
          wrap.className = "doc-hover";
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "btn secondary"; btn.style.padding = "4px 10px";
          btn.textContent = "\u{1F4C4} " + r.sonstige.length;
          btn.title = r.sonstige.map(s => s.title).join("\n");
          const menu = document.createElement("div");
          menu.className = "doc-hover-menu";
          r.sonstige.forEach(s => {
            const it = document.createElement("button");
            it.type = "button"; it.className = "doc-hover-item";
            it.textContent = s.title;
            it.title = s.title;
            it.addEventListener("click", async ev => {
              ev.stopPropagation();
              try { await api("/api/documents/" + s.id + "/open", { method: "POST" }); }
              catch (e) { alert("Fehler: " + e.message); }
            });
            menu.appendChild(it);
          });
          // Menue an den Body haengen und fix positionieren -> laeuft ueber den Tabellenrand
          let hideTimer = null;
          const openMenu = () => {
            clearTimeout(hideTimer);
            menu.classList.add("open");
            const r = btn.getBoundingClientRect();
            menu.style.top = (r.bottom + 4) + "px";
            menu.style.left = Math.min(r.left, window.innerWidth - menu.offsetWidth - 12) + "px";
          };
          const closeMenu = () => { hideTimer = setTimeout(() => menu.classList.remove("open"), 250); };
          wrap.addEventListener("mouseenter", openMenu);
          wrap.addEventListener("mouseleave", closeMenu);
          menu.addEventListener("mouseenter", openMenu);
          menu.addEventListener("mouseleave", closeMenu);
          btn.addEventListener("click", ev => {
            ev.stopPropagation();
            menu.classList.contains("open") ? menu.classList.remove("open") : openMenu();
          });
          document.body.appendChild(menu);
          return wrap;
        }
        const span = document.createElement("span");
        span.className = "muted small";
        span.textContent = "\u2013";
        return span;
      }
    ]);
    const tbodyP = document.querySelector("#tbl-properties tbody");
    [...tbodyP.children].forEach((tr, i) => {
      const r = cachedProperties[i];
      if (!r) return;
      tr.style.cursor = "pointer";
      tr.title = "Klicken: Fl\u00e4chen dieser Immobilie anzeigen/verbergen";
      tr.addEventListener("click", () => toggleFlaechen(r, tr));
    });
  }

  // ===== Neues Objekt: Stufen-Flow (Code + Notarvertrag -> auswerten -> Felder -> Sonstige -> speichern) =====
  let pNotarFiles = [];
  let pNotarDocId = null;
  let pNotarNameTouched = false;
  let pSonsFiles = [];
  let pSonsNameTouched = false;
  let sonstigeDocIds = [];

  function todayStr() {
    const d = new Date();
    return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
  }

  function fmtDatum(iso) {
    if (!iso) return "";
    const m = String(iso).match(/^\d{4}-\d{2}-\d{2}/);
    return m ? `${m[3]}.${m[2]}.${m[1]}` : iso;
  }

  function todayDe() {
    const d = new Date();
    return String(d.getDate()).padStart(2, "0") + "." + String(d.getMonth() + 1).padStart(2, "0") + "." + d.getFullYear();
  }

  // ---- Kacheln: sortieren (◀ ▶), drehen (↻), Grossansicht (Klick) - fuer beide Stufen ----
  function renderDocPages(files, row, redraw) {
    row.innerHTML = "";
    files.forEach((f, i) => {
      const card = document.createElement("div");
      card.className = "page-card";
      const kind = fileKind(f.name);
      let thumb;
      if (kind === "image") {
        thumb = document.createElement("img");
        thumb.src = URL.createObjectURL(f);
        thumb.className = "page-thumb";
        thumb.onload = () => URL.revokeObjectURL(thumb.src);
      } else {
        thumb = document.createElement("div");
        thumb.className = "page-thumb pdf";
        thumb.textContent = "\u{1F4C4} PDF";
      }
      thumb.title = "Klicken: gross anzeigen";
      thumb.style.cursor = "zoom-in";
      thumb.addEventListener("click", () => showLightbox(f));
      card.appendChild(thumb);
      const lab = document.createElement("span");
      lab.className = "muted small";
      lab.textContent = "Seite " + (i + 1);
      const btns = document.createElement("div");
      btns.className = "page-btns";
      const bL = document.createElement("button");
      bL.type = "button"; bL.className = "btn secondary"; bL.textContent = "\u25c0";
      bL.title = "Nach vorne schieben"; bL.disabled = i === 0;
      bL.addEventListener("click", () => {
        const j = i - 1; if (j < 0) return;
        [files[i], files[j]] = [files[j], files[i]]; redraw();
      });
      const bR = document.createElement("button");
      bR.type = "button"; bR.className = "btn secondary"; bR.textContent = "\u25b6";
      bR.title = "Nach hinten schieben"; bR.disabled = i === files.length - 1;
      bR.addEventListener("click", () => {
        const j = i + 1; if (j >= files.length) return;
        [files[i], files[j]] = [files[j], files[i]]; redraw();
      });
      const rot = document.createElement("button");
      rot.type = "button"; rot.className = "btn secondary"; rot.textContent = "\u21bb";
      if (kind === "image") {
        rot.title = "Bild um 90 Grad drehen";
        rot.addEventListener("click", () => rotateDocFile(files, i, redraw));
      } else {
        rot.disabled = true; rot.title = "Nur Bilder koennen gedreht werden";
      }
      btns.append(bL, bR, rot);
      card.append(lab, btns);
      row.appendChild(card);
    });
  }

  async function rotateDocFile(files, i, redraw) {
    const f = files[i];
    if (!f || !f.type || !f.type.startsWith("image/")) return;
    const bmp = await createImageBitmap(f);
    const c = document.createElement("canvas");
    c.width = bmp.height; c.height = bmp.width;
    const ctx = c.getContext("2d");
    ctx.translate(c.width / 2, c.height / 2);
    ctx.rotate(Math.PI / 2);
    ctx.drawImage(bmp, -bmp.width / 2, -bmp.height / 2);
    const blob = await new Promise(res => c.toBlob(res, "image/jpeg", 0.92));
    files[i] = new File([blob], (f.name || "seite.jpg").replace(/\.[^.]+$/, "") + ".jpg", { type: "image/jpeg" });
    redraw();
  }

  function showLightbox(f) {
    let lb = document.getElementById("lightbox");
    if (!lb) {
      lb = document.createElement("div");
      lb.id = "lightbox";
      lb.className = "lightbox";
      lb.addEventListener("click", () => lb.classList.add("hidden"));
      document.body.appendChild(lb);
    }
    lb.innerHTML = "";
    lb.classList.remove("hidden");
    const kind = fileKind(f.name);
    if (kind === "image") {
      const im = document.createElement("img");
      im.src = URL.createObjectURL(f);
      im.onload = () => URL.revokeObjectURL(im.src);
      lb.appendChild(im);
    } else if (kind === "video") {
      const v = document.createElement("video");
      v.src = URL.createObjectURL(f); v.controls = true;
      lb.appendChild(v);
    } else {
      const fr = document.createElement("iframe");
      fr.src = URL.createObjectURL(f);
      lb.appendChild(fr);
    }
    const hint = document.createElement("p");
    hint.className = "lightbox-hint";
    hint.textContent = "Klicken zum Schlie\u00dfen \u2013 " + f.name;
    lb.appendChild(hint);
  }

  // ---- Drop-Zone verdrahten (wie Posteingang) ----
  function wireDrop(dropEl, inputEl, onFiles) {
    dropEl.addEventListener("dragover", e => { e.preventDefault(); dropEl.classList.add("drag"); });
    dropEl.addEventListener("dragleave", () => dropEl.classList.remove("drag"));
    dropEl.addEventListener("drop", e => {
      e.preventDefault();
      dropEl.classList.remove("drag");
      inputEl.files = e.dataTransfer.files;
      onFiles([...e.dataTransfer.files]);
    });
    inputEl.addEventListener("change", () => onFiles([...inputEl.files]));
  }

  // ---- Finanzierung: Kreditfinanziert (blau) / Eigenfinanziert (gelb) ----
  let pFinanzierung = "";
  function setFinanzierung(wert) {
    pFinanzierung = wert;
    $("fin-kredit").classList.toggle("active", wert === "kredit");
    $("fin-eigen").classList.toggle("active", wert === "eigen");
  }
  $("fin-kredit").addEventListener("click", () => setFinanzierung(pFinanzierung === "kredit" ? "" : "kredit"));
  $("fin-eigen").addEventListener("click", () => setFinanzierung(pFinanzierung === "eigen" ? "" : "eigen"));

  // ---- Abbrechen-Button neben "Neue Immobilie" (nicht-technisch: "Doch nicht") ----
  function closePropForm() {
    $("form-property").classList.add("hidden");
    $("btn-prop-abbruch").classList.add("hidden");
    $("btn-show-prop-form").classList.remove("hidden");
    // Formular-Zustand zuruecksetzen
    pNotarFiles = []; pNotarDocId = null; pNotarNameTouched = false;
    pSonsFiles = []; pSonsNameTouched = false; sonstigeDocIds = []; pFinanzierung = "";
    setFinanzierung("");
    $("p-notarvertrag").value = "";
    $("p-notar-pages").innerHTML = "";
    $("p-notar-name").value = "";
    $("p-notar-control").classList.add("hidden");
    $("p-notar-done").classList.add("hidden");
    $("p-notar-drop").classList.remove("hidden");
    $("p-step1").classList.remove("hidden");
    $("p-fields").classList.add("hidden");
    $("p-finanz").classList.add("hidden");
    ["pf-kreditsumme","pf-eigenkapital","pf-zinssatz","pf-eff","pf-laufzeit"].forEach(id => { $(id).value = ""; });
    $("p-flaechen").classList.add("hidden");
    ["f-flur1","f-flur2","f-grundstueck","f-wohnflaeche","f-zimmer","f-kueche","f-bad","f-wohnraum","f-windfang","f-terrasse","f-garagen"].forEach(id => { $(id).value = ""; });
    $("p-sonstige").classList.add("hidden");
    $("p-sonstige-drop").classList.remove("hidden");
    $("p-sonstige-control").classList.add("hidden");
    $("p-sonstige-pages").innerHTML = "";
    $("p-sonstige-name").value = "";
    $("p-sonstige-list").innerHTML = "";
    $("form-property").reset();
  }
  $("btn-prop-abbruch").addEventListener("click", closePropForm);

  document.addEventListener("click", ev => {
    if (!ev.target.closest(".doc-hover-menu") && !ev.target.closest(".doc-hover")) {
      document.querySelectorAll(".doc-hover-menu.open").forEach(m => m.classList.remove("open"));
    }
  });

  $("btn-show-prop-form").addEventListener("click", () => {
    $("form-property").classList.toggle("hidden");
    const offen = !$("form-property").classList.contains("hidden");
    // Button-Tausch an gleicher Stelle: offen -> "Erfassung abbrechen", zu -> "+ Neue Immobilie"
    $("btn-show-prop-form").classList.toggle("hidden", offen);
    $("btn-prop-abbruch").classList.toggle("hidden", !offen);
    if (!offen) return;
    // Code automatisch: IM01 bei leerer Liste, sonst fortlaufend IM02, IM03 ...
    let n = 1;
    if (cachedProperties.length) {
      const last = cachedProperties[cachedProperties.length - 1].code;
      n = parseInt(last.replace(/\D/g, ""), 10) + 1;
    }
    $("p-code").value = "IM" + String(n).padStart(2, "0");
    // Alles zuruecksetzen (Stufe 1)
    pNotarFiles = []; pNotarDocId = null; pNotarNameTouched = false;
    pSonsFiles = []; pSonsNameTouched = false; sonstigeDocIds = [];
    $("p-notarvertrag").value = "";
    $("p-notar-pages").innerHTML = "";
    $("p-notar-name").value = "";
    $("p-notar-control").classList.add("hidden");
    $("p-notar-done").classList.add("hidden");
    $("p-notar-drop").classList.remove("hidden");
    $("p-step1").classList.remove("hidden");
    $("p-fields").classList.add("hidden");
    $("p-finanz").classList.add("hidden");
    ["pf-kreditsumme","pf-eigenkapital","pf-zinssatz","pf-eff","pf-laufzeit"].forEach(id => { $(id).value = ""; });
    $("p-flaechen").classList.add("hidden");
    ["f-flur1","f-flur2","f-grundstueck","f-wohnflaeche","f-zimmer","f-kueche","f-bad","f-wohnraum","f-windfang","f-terrasse","f-garagen"].forEach(id => { $(id).value = ""; });
    $("p-sonstige").classList.add("hidden");
    $("p-sonstige-drop").classList.remove("hidden");
    $("p-sonstige-control").classList.add("hidden");
    $("p-sonstige-pages").innerHTML = "";
    $("p-sonstige-name").value = "";
    $("p-sonstige-list").innerHTML = "";
    refreshPropAiStatus();
  });

  // ---- Stufe 1: Notarvertrag ----
  const notarRedraw = () => renderDocPages(pNotarFiles, $("p-notar-pages"), notarRedraw);

  function onNotarFiles(files) {
    pNotarFiles = files;
    pNotarNameTouched = false;
    $("p-notar-name").value = ($("p-code").value || "IM00") + "_Notarvertrag_" + todayDe();
    notarRedraw();
    $("p-notar-control").classList.toggle("hidden", !files.length);
    $("p-notar-done").classList.add("hidden");
    $("p-fields").classList.add("hidden");
  }
  wireDrop($("p-notar-drop"), $("p-notarvertrag"), onNotarFiles);
  $("p-notar-name").addEventListener("input", () => { pNotarNameTouched = true; });

  $("p-notar-analyze").addEventListener("click", async () => {
    if (!pNotarFiles.length) { alert("Bitte zuerst den Notarvertrag einwerfen (Bilder oder PDF)."); return; }
    const btn = $("p-notar-analyze");
    btn.disabled = true; btn.textContent = "Zusammenf\u00fcgen, Ablegen und Auswerten ... (einen Moment)";
    try {
      const fd = new FormData();
      pNotarFiles.forEach(f => fd.append("files", f));
      fd.append("code", $("p-code").value);
      fd.append("dateiname", $("p-notar-name").value.trim());
      fd.append("dateiname_bearbeitet", pNotarNameTouched ? "1" : "0");
      const r = await api("/api/properties/analyze-notar", { method: "POST", body: fd });
      pNotarDocId = r.doc_id;
      if (!pNotarNameTouched) $("p-notar-name").value = r.ablage_name || $("p-notar-name").value;
      // Drop-Kasten + Kontrolle weg, abgelegtes Dokument einsehbar
      $("p-notar-drop").classList.add("hidden");
      $("p-notar-control").classList.add("hidden");
      $("p-notar-done").classList.remove("hidden");
      $("p-notar-done-info").textContent =
        "Abgelegt unter 01 Urkunden/" + $("p-code").value + "/" + (r.ablage_name || "")
        + (r.hinweis ? " \u2013 " + r.hinweis : "");
      // KI-Vorschlag in die Felder
      const v = r.vorschlag || {};
      $("p-address").value = v.strasse || "";
      $("p-plz").value = v.plz || "";
      $("p-city").value = v.ort || "";
      $("p-purchase_date").value = v.uebergabe || "";
      $("p-fields").classList.remove("hidden");
      $("p-fields").scrollIntoView({ behavior: "smooth", block: "nearest" });
      const fehlend = ["strasse", "plz", "ort", "uebergabe"].filter(k => !v[k]).length;
      setMsg(fehlend
        ? "Notarvertrag abgelegt und ausgelesen. Nicht erkannte Felder bitte von Hand nachtragen (" + fehlend + " leer)."
        : "Notarvertrag abgelegt und ausgelesen \u2013 bitte kurz gegenpruefen und \u201eAuswahl best\u00e4tigen\u201c klicken.");
    } catch (e) {
      alert("Fehler beim Auswerten: " + e.message);
    }
    btn.disabled = false; btn.textContent = "Zusammenf\u00fcgen, Ablegen und Auswerten";
  });

  $("p-notar-cancel").addEventListener("click", () => {
    pNotarFiles = []; pNotarNameTouched = false;
    $("p-notarvertrag").value = "";
    $("p-notar-pages").innerHTML = "";
    $("p-notar-name").value = "";
    $("p-notar-control").classList.add("hidden");
    $("p-fields").classList.add("hidden");
  });

  $("p-notar-open").addEventListener("click", async () => {
    if (!pNotarDocId) return;
    try { await api("/api/documents/" + pNotarDocId + "/open", { method: "POST" }); }
    catch (e) { alert("Fehler beim \u00d6ffnen: " + e.message); }
  });

  // ---- Stufe 2: "Auswahl bestaetigen" klappt alles zu, nur Sonstige-Unterlagen bleibt offen ----
  $("form-property").addEventListener("submit", e => {
    e.preventDefault();
    if (!pNotarDocId) {
      alert("Bitte zuerst den Notarvertrag zusammenf\u00fcgen, ablegen und auswerten.");
      return;
    }
    if (!pFinanzierung) {
      alert("Bitte zuerst ausw\u00e4hlen, ob die Immobilie fremdfinanziert oder eigenfinanziert ist.");
      return;
    }
    $("p-step1").classList.add("hidden");
    $("p-notar-drop").classList.add("hidden");
    $("p-notar-done").classList.add("hidden");
    $("p-fields").classList.add("hidden");
    if (pFinanzierung === "kredit") {
      // Fremdfinanziert: zuerst die Rahmenbedingungen des Kredits erfassen
      $("p-finanz").classList.remove("hidden");
      $("p-finanz").scrollIntoView({ behavior: "smooth", block: "nearest" });
      setMsg("Auswahl best\u00e4tigt. Jetzt die Rahmenbedingungen der Fremdfinanzierung eintragen.");
    } else {
      $("p-flaechen").classList.remove("hidden");
      $("p-flaechen").scrollIntoView({ behavior: "smooth", block: "nearest" });
      setMsg("Auswahl best\u00e4tigt. Jetzt die Fl\u00e4chen und R\u00e4ume pflegen und \u201eSpeichern\u201c klicken.");
    }
  });

  // ---- Stufe 2a: Rahmenbedingungen der Fremdfinanzierung ----
  $("p-finanz-zurueck").addEventListener("click", () => {
    $("p-finanz").classList.add("hidden");
    $("p-fields").classList.remove("hidden");
    $("p-fields").scrollIntoView({ behavior: "smooth", block: "nearest" });
  });
  $("p-finanz-weiter").addEventListener("click", () => {
    $("p-finanz").classList.add("hidden");
    $("p-flaechen").classList.remove("hidden");
    $("p-flaechen").scrollIntoView({ behavior: "smooth", block: "nearest" });
    setMsg("Rahmenbedingungen \u00fcbernommen. Jetzt die Fl\u00e4chen und R\u00e4ume pflegen und \u201eSpeichern\u201c klicken.");
  });

  // ---- Stufe 2b: Flaechen und Raeume (von Hand) ----
  $("p-flaechen-zurueck").addEventListener("click", () => {
    $("p-flaechen").classList.add("hidden");
    $("p-fields").classList.remove("hidden");
    $("p-fields").scrollIntoView({ behavior: "smooth", block: "nearest" });
    setMsg("Zur\u00fcck bei den Stammdaten \u2013 \u00e4ndern und wieder \u201eAuswahl best\u00e4tigen\u201c klicken.");
  });

  $("p-flaechen-save").addEventListener("click", () => {
    if (!$("f-flur1").value.trim()) {
      alert("Bitte mindestens das erste Flur / Flurst\u00fcck angeben (Pflichtangabe).");
      return;
    }
    const gs = parseFloat(($("f-grundstueck").value || "").replace(",", "."));
    const wf = parseFloat(($("f-wohnflaeche").value || "").replace(",", "."));
    if (!isNaN(gs) && !isNaN(wf) && wf >= gs) {
      alert("Die Grundstücksfläche muss größer sein als die Wohnfläche. Bitte prüfen.");
      return;
    }
    $("p-flaechen").classList.add("hidden");
    $("p-sonstige").classList.remove("hidden");
    $("p-sonstige").scrollIntoView({ behavior: "smooth", block: "nearest" });
    setMsg("Fl\u00e4chen gespeichert. Jetzt optional sonstige Unterlagen einspielen \u2013 oder \u201eObjekt anlegen\u201c.");
  });

  $("p-sonstige-zurueck").addEventListener("click", () => {
    $("p-sonstige").classList.add("hidden");
    $("p-fields").classList.remove("hidden");
    $("p-fields").scrollIntoView({ behavior: "smooth", block: "nearest" });
    setMsg("Zur\u00fcck bei den Stammdaten \u2013 \u00e4ndern und wieder \u201eAuswahl best\u00e4tigen\u201c klicken.");
  });

  // ---- Stufe 3: Sonstige Unterlagen (Schleife: einwerfen -> ablegen -> naechste) ----
  const sonsRedraw = () => renderDocPages(pSonsFiles, $("p-sonstige-pages"), sonsRedraw);

  function onSonsFiles(files) {
    pSonsFiles = files;
    pSonsNameTouched = false;
    $("p-sonstige-name").value = "";
    $("p-sonstige-name").placeholder = "KI liest die Unterlage ... (einen Moment)";
    sonsRedraw();
    $("p-sonstige-drop").classList.add("hidden");
    $("p-sonstige-control").classList.toggle("hidden", !files.length);
    if (!files.length) return;
    // KI-Vorschlag fuer den Dateinamen holen
    const fd = new FormData();
    pSonsFiles.forEach(f => fd.append("files", f));
    fd.append("code", $("p-code").value);
    api("/api/properties/sonstige-vorschlag", { method: "POST", body: fd }).then(r => {
      if (!pSonsNameTouched) $("p-sonstige-name").value = r.dateiname || (($("p-code").value || "IM00") + "_Sonstige Unterlage_Unterlage_" + todayDe());
      $("p-sonstige-name").placeholder = "";
      if (r.hinweis) setMsg(r.hinweis);
    }).catch(e => {
      $("p-sonstige-name").placeholder = "";
      setMsg("KI-Vorschlag fehlgeschlagen (" + e.message + ") \u2013 Dateiname bitte von Hand eintragen.");
    });
  }
  wireDrop($("p-sonstige-drop"), $("p-sonstige-files"), onSonsFiles);
  $("p-sonstige-name").addEventListener("input", () => { pSonsNameTouched = true; });

  $("p-sonstige-ablegen-btn").addEventListener("click", async () => {
    if (!pSonsFiles.length) { alert("Bitte zuerst eine Unterlage einwerfen."); return; }
    if (!$("p-sonstige-name").value.trim()) { alert("Bitte einen Dateinamen angeben."); return; }
    const btn = $("p-sonstige-ablegen-btn");
    btn.disabled = true; btn.textContent = "Ablegen ...";
    try {
      const fd = new FormData();
      pSonsFiles.forEach(f => fd.append("files", f));
      fd.append("code", $("p-code").value);
      fd.append("dateiname", $("p-sonstige-name").value.trim());
      const r = await api("/api/properties/sonstige-ablegen", { method: "POST", body: fd });
      sonstigeDocIds.push(r.doc_id);
      const li = document.createElement("li");
      li.textContent = "\u2713 abgelegt: " + r.ablage_name;
      $("p-sonstige-list").appendChild(li);
      // Auswahl zuruecksetzen -> naechste Unterlage kann eingeworfen werden
      pSonsFiles = []; pSonsNameTouched = false;
      $("p-sonstige-files").value = "";
      $("p-sonstige-pages").innerHTML = "";
      $("p-sonstige-name").value = "";
      $("p-sonstige-control").classList.add("hidden");
      $("p-sonstige-drop").classList.remove("hidden");
      setMsg("Unterlage abgelegt. Die n\u00e4chste kann eingeworfen werden \u2013 oder \u201eObjekt anlegen\u201c.");
    } catch (e) {
      alert("Fehler beim Ablegen: " + e.message);
    }
    btn.disabled = false; btn.textContent = "Datei ablegen";
  });

  $("p-sonstige-cancel").addEventListener("click", () => {
    pSonsFiles = []; pSonsNameTouched = false;
    $("p-sonstige-files").value = "";
    $("p-sonstige-pages").innerHTML = "";
    $("p-sonstige-name").value = "";
    $("p-sonstige-control").classList.add("hidden");
    $("p-sonstige-drop").classList.remove("hidden");
  });

  // ---- Abschluss: Objekt speichern -> Eintrag in der Tabelle ----
  $("p-sonstige-save").addEventListener("click", async () => {
    if (pSonsFiles.length) {
      alert("Es liegt noch eine nicht abgelegte Unterlage bereit. Bitte zuerst \u201eDatei ablegen\u201c klicken oder \u00fcber \u201eAndere Dateien w\u00e4hlen\u201c verwerfen.");
      return;
    }
    if (!$("p-address").value.trim()) { alert("Bitte Stra\u00dfe und Nummer angeben."); return; }
    if (!$("p-plz").value.trim()) { alert("Bitte die Postleitzahl angeben."); return; }
    if (!$("p-city").value.trim()) { alert("Bitte den Ort angeben."); return; }
    try {
      const fd = new FormData();
      fd.append("code", $("p-code").value);
      fd.append("address", $("p-address").value || "");
      fd.append("plz", $("p-plz").value || "");
      fd.append("city", $("p-city").value || "");
      fd.append("purchase_date", $("p-purchase_date").value || "");
      fd.append("finanzierung", pFinanzierung || "");
      fd.append("flur", $("f-flur1").value || "");
      fd.append("flurstueck", $("f-flur2").value || "");
      fd.append("grundstueck_flaeche", $("f-grundstueck").value || "");
      fd.append("wohnflaeche", $("f-wohnflaeche").value || "");
      fd.append("zimmer", $("f-zimmer").value || "");
      fd.append("garagenstellplaetze", $("f-garagen").value || "");
      fd.append("kreditsumme", $("pf-kreditsumme").value || "");
      fd.append("eigenkapital", $("pf-eigenkapital").value || "");
      fd.append("zinssatz", $("pf-zinssatz").value || "");
      fd.append("eff_zinssatz", $("pf-eff").value || "");
      fd.append("laufzeit_jahre", $("pf-laufzeit").value || "");
      fd.append("raeume", JSON.stringify([
        { raum: "K\u00fcche", flaeche: parseFloat(($("f-kueche").value || "").replace(",", ".")) },
        { raum: "Bad", flaeche: parseFloat(($("f-bad").value || "").replace(",", ".")) },
        { raum: "Wohnraum", flaeche: parseFloat(($("f-wohnraum").value || "").replace(",", ".")) },
        { raum: "Windfang", flaeche: parseFloat(($("f-windfang").value || "").replace(",", ".")) },
        { raum: "Terrasse", flaeche: parseFloat(($("f-terrasse").value || "").replace(",", ".")) },
      ].filter(r => !isNaN(r.flaeche))));
      fd.append("notar_doc_id", pNotarDocId || 0);
      fd.append("sonstige_doc_ids", sonstigeDocIds.join(","));
      await api("/api/properties", { method: "POST", body: fd });
      $("form-property").classList.add("hidden");
      $("form-property").reset();
      $("btn-prop-abbruch").classList.add("hidden");
      $("btn-show-prop-form").classList.remove("hidden");
      pFinanzierung = ""; setFinanzierung("");
      pNotarFiles = []; pNotarDocId = null; pNotarNameTouched = false;
      pSonsFiles = []; pSonsNameTouched = false; sonstigeDocIds = [];
      $("p-notar-control").classList.add("hidden");
      $("p-notar-done").classList.add("hidden");
      $("p-notar-drop").classList.remove("hidden");
        $("p-step1").classList.remove("hidden");
      $("p-fields").classList.add("hidden");
      $("p-sonstige").classList.add("hidden");
      $("p-sonstige-control").classList.add("hidden");
      $("p-sonstige-drop").classList.remove("hidden");
      $("p-sonstige-list").innerHTML = "";
      await loadObjects();
    } catch (err) { alert("Fehler: " + err.message); }
  });

  // Ollama-Statuskaestchen unten rechts (nur Immobilienbestand-Seite)
  async function refreshPropAiStatus() {
    const el = $("prop-ai-status");
    if (!el) return;
    el.textContent = "Pr\u00fcfe KI-Status ...";
    try {
      const st = await api("/api/ai/status");
      const v = "App v" + (st.app_version || "1.6.4") + (st.ollama_version ? " \u00b7 Ollama v" + st.ollama_version : "");
      const laeuft = st.ollama_running && st.model_available;
      setAiStatus(el, laeuft, laeuft ? "KI OLLAMA" : "OLLAMA-Problem",
        laeuft ? v : v + (st.ollama_running ? " \u2013 Modell fehlt (Konsole: ollama pull llama3.2:3b)" : " \u2013 Ollama l\u00e4uft nicht (Startmen\u00fc \u2192 Ollama)"));
    } catch (e) {
      setAiStatus(el, false, "OLLAMA-Problem", "Status konnte nicht gepr\u00fcft werden: " + e.message);
    }
  }


  // ---------------------------------------------------------------- Mieter
  async function loadTenants() {
    const rows = await api("/api/tenants");
    cachedTenants = rows;
    fill("tbl-tenants", rows, [
      r => {
        if (!r.code) return "\u2013";
        const b = document.createElement("span");
        b.className = "code-badge";
        b.textContent = r.code;
        return b;
      },
      r => {
        const d = document.createElement("div");
        const l1 = document.createElement("div");
        l1.className = "mieter-name";
        l1.textContent = r.name || "\u2013";
        l1.title = r.geburtsdatum || r.geburtsort
          ? "Geburtsdatum: " + (r.geburtsdatum ? fmtDatum(r.geburtsdatum) : "\u2013")
            + " \u00b7 Geburtsort: " + (r.geburtsort || "\u2013")
          : "";
        d.appendChild(l1);
        if (r.name2) {
          const l2 = document.createElement("div");
          l2.className = "mieter-name";
          l2.textContent = r.name2;
          l2.title = r.geburtsdatum2 || r.geburtsort2
            ? "Geburtsdatum: " + (r.geburtsdatum2 ? fmtDatum(r.geburtsdatum2) : "\u2013")
              + " \u00b7 Geburtsort: " + (r.geburtsort2 || "\u2013")
            : "";
          d.appendChild(l2);
        }
        return d;
      },
      r => {
        const d = document.createElement("div");
        const t = document.createElement("div");
        t.textContent = r.phone || "\u2013";
        const e = document.createElement("div");
        e.className = "muted small";
        e.textContent = r.email || "";
        d.append(t, e);
        return d;
      },
      r => {
        if (!r.property_code) return "\u2013";
        const b = document.createElement("button");
        b.type = "button"; b.className = "code-badge link"; b.style.cursor = "pointer";
        b.textContent = r.property_code;
        b.title = "Zum Immobilienbestand springen";
        b.addEventListener("click", ev => {
          ev.stopPropagation();
          const btn = document.querySelector("button[data-page=\"objects\"]");
          if (btn) btn.click();
        });
        return b;
      },
      r => (r.einzugsdatum ? fmtDatum(r.einzugsdatum) : "\u2013"),
      r => (r.auszugsdatum ? fmtDatum(r.auszugsdatum) : "\u2013"),
      r => {
        if (r.mietvertrag_doc_id) {
          const b = document.createElement("button");
          b.type = "button";
          b.className = "btn secondary"; b.style.padding = "4px 10px";
          b.textContent = "\u{1F4DC} \u00d6ffnen";
          b.title = r.mietvertrag_title || "";
          b.addEventListener("click", async ev => {
            ev.stopPropagation();
            try { await api("/api/documents/" + r.mietvertrag_doc_id + "/open", { method: "POST" }); }
            catch (e) { alert("Fehler: " + e.message); }
          });
          return b;
        }
        const span = document.createElement("span");
        span.className = "muted small";
        span.textContent = "\u2013";
        return span;
      },
      r => {
        if (r.sonstige && r.sonstige.length) {
          const wrap = document.createElement("div");
          wrap.className = "doc-hover";
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "btn secondary"; btn.style.padding = "4px 10px";
          btn.textContent = "\u{1F4C4} " + r.sonstige.length;
          btn.title = r.sonstige.map(s => s.title).join("\n");
          const menu = document.createElement("div");
          menu.className = "doc-hover-menu";
          r.sonstige.forEach(s => {
            const it = document.createElement("button");
            it.type = "button"; it.className = "doc-hover-item";
            it.textContent = s.title;
            it.title = s.title;
            it.addEventListener("click", async ev => {
              ev.stopPropagation();
              try { await api("/api/documents/" + s.id + "/open", { method: "POST" }); }
              catch (e) { alert("Fehler: " + e.message); }
            });
            menu.appendChild(it);
          });
          let hideTimer = null;
          const openMenu = () => {
            clearTimeout(hideTimer);
            menu.classList.add("open");
            const rc = btn.getBoundingClientRect();
            menu.style.top = (rc.bottom + 4) + "px";
            menu.style.left = Math.min(rc.left, window.innerWidth - menu.offsetWidth - 12) + "px";
          };
          const closeMenu = () => { hideTimer = setTimeout(() => menu.classList.remove("open"), 250); };
          wrap.addEventListener("mouseenter", openMenu);
          wrap.addEventListener("mouseleave", closeMenu);
          menu.addEventListener("mouseenter", openMenu);
          menu.addEventListener("mouseleave", closeMenu);
          btn.addEventListener("click", ev => {
            ev.stopPropagation();
            menu.classList.contains("open") ? menu.classList.remove("open") : openMenu();
          });
          document.body.appendChild(menu);
          return wrap;
        }
        const span = document.createElement("span");
        span.className = "muted small";
        span.textContent = "\u2013";
        return span;
      },
      r => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "btn secondary"; b.style.padding = "4px 10px";
        b.textContent = "\u270f"; b.title = "Mieter bearbeiten";
        b.addEventListener("click", ev => {
          ev.stopPropagation();
          openTenantEdit(r.id);
        });
        return b;
      }
    ]);
  }

  async function openTenantEdit(id) {
    try {
      const d = await api("/api/tenants/" + id + "/detail");
      const m = $("tenant-edit-modal");
      $("te-titel").textContent = (d.tenant.code ? d.tenant.code + " \u00b7 " : "") + (d.tenant.name || "Mieter bearbeiten");
      $("te-name").value = d.tenant.name || "";
      $("te-name2").value = d.tenant.name2 || "";
      $("te-phone").value = d.tenant.phone || "";
      $("te-email").value = d.tenant.email || "";
      $("te-objekt").value = d.tenant.property_id || "";
      $("te-einzug").value = d.tenant.einzugsdatum || "";
      $("te-auszug").value = d.tenant.auszugsdatum || "";
      $("te-mietbeginn").value = d.tenant.mietbeginn || "";
      $("te-mietende").value = d.tenant.mietende || "";
      $("te-kaltmiete").value = d.tenant.kaltmiete || "";
      $("te-betriebskosten").value = d.tenant.betriebskosten || "";
      $("te-kaution").value = d.tenant.kaution || "";
      $("te-hoehe").value = d.tenant.mieterhoehung || "";
      $("te-staffel").value = d.tenant.staffelmieten || "";
      // Auswahl: aktuelle Immobilie + alle Immobilien im Leerstand
      const sel = $("te-objekt");
      const props = await api("/api/properties");
      const aktuell = sel.value;
      sel.innerHTML = "";
      const o0 = document.createElement("option");
      o0.value = ""; o0.textContent = "\u2013 keine Verkn\u00fcpfung \u2013";
      sel.appendChild(o0);
      props.forEach(p => {
        if (p.mieter_id && p.mieter_id !== id) return; // nur Leerstand oder die eigene Verknuepfung
        const o = document.createElement("option");
        o.value = p.id;
        o.textContent = p.code + " \u00b7 " + [p.address, [p.plz, p.city].filter(Boolean).join(" ")].filter(Boolean).join(", ");
        sel.appendChild(o);
      });
      sel.value = aktuell;
      m.dataset.id = id;
      m.classList.remove("hidden");
    } catch (e) { alert("Fehler: " + e.message); }
  }
  $("te-close").addEventListener("click", () => $("tenant-edit-modal").classList.add("hidden"));
  $("te-save").addEventListener("click", async () => {
    const id = $("tenant-edit-modal").dataset.id;
    if (!id) return;
    try {
      await api("/api/tenants/" + id, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: $("te-name").value.trim() || null,
          name2: $("te-name2").value.trim() || null,
          phone: $("te-phone").value.trim() || null,
          email: $("te-email").value.trim() || null,
          property_id: $("te-objekt").value || null,
          einzugsdatum: $("te-einzug").value || null,
          auszugsdatum: $("te-auszug").value || null,
          mietbeginn: $("te-mietbeginn").value || null,
          mietende: $("te-mietende").value || null,
          kaltmiete: $("te-kaltmiete").value || null,
          betriebskosten: $("te-betriebskosten").value || null,
          kaution: $("te-kaution").value || null,
          mieterhoehung: $("te-hoehe").value || null,
          staffelmieten: $("te-staffel").value || null,
        }),
      });
      $("tenant-edit-modal").classList.add("hidden");
      await loadTenants();
    } catch (e) { alert("Fehler beim Speichern: " + e.message); }
  });

  // ===== Mieterbestand: Stufen-Flow (Code + Mietvertrag -> Stammdaten -> Flaechen -> Sonstige -> anlegen) =====
  // Hinweis: Kontaktdaten/Immobilienbezug des Mieters stehen in der Spalten-Struktur (renderers unten)
  let cachedTenants = [];
  let mvFiles = [];
  let mvDocId = null;
  let mvNameTouched = false;
  let mvSonsFiles = [];
  let mvSonsNameTouched = false;
  let mvSonstigeDocIds = [];

  const mvRedraw = () => renderDocPages(mvFiles, $("mv-pages"), mvRedraw);

  function onMvFiles(files) {
    mvFiles = files;
    mvNameTouched = false;
    $("mv-name").value = ($("mv-code").value || "MV00") + "_Mietvertrag_" + todayDe();
    mvRedraw();
    $("mv-control").classList.toggle("hidden", !files.length);
    $("mv-done").classList.add("hidden");
    $("mv-fields").classList.add("hidden");
  }
  wireDrop($("mv-drop"), $("mv-vertrag"), onMvFiles);
  $("mv-name").addEventListener("input", () => { mvNameTouched = true; });

  $("mv-analyze").addEventListener("click", async () => {
    if (!mvFiles.length) { alert("Bitte zuerst den Mietvertrag einwerfen (Bilder oder PDF)."); return; }
    const btn = $("mv-analyze");
    btn.disabled = true; btn.textContent = "Zusammenf\u00fcgen, Ablegen und Auswerten ... (einen Moment)";
    try {
      const fd = new FormData();
      mvFiles.forEach(f => fd.append("files", f));
      fd.append("code", $("mv-code").value);
      fd.append("dateiname", $("mv-name").value.trim());
      fd.append("dateiname_bearbeitet", mvNameTouched ? "1" : "0");
      const r = await api("/api/tenants/analyze-mietvertrag", { method: "POST", body: fd });
      mvDocId = r.doc_id;
      if (!mvNameTouched) $("mv-name").value = r.ablage_name || $("mv-name").value;
      $("mv-drop").classList.add("hidden");
      $("mv-control").classList.add("hidden");
      $("mv-done").classList.remove("hidden");
      $("mv-done-info").textContent =
        "Abgelegt unter 05 Mietverh\u00e4ltnisse - Mieterakten/" + $("mv-code").value + "/" + (r.ablage_name || "")
        + (r.hinweis ? " \u2013 " + r.hinweis : "");
      const v = r.vorschlag || {};
      $("mv-mieter1").value = v.mieter1 || "";
      $("mv-mieter2").value = v.mieter2 || "";
      $("mv-fields").classList.remove("hidden");
      $("mv-fields").scrollIntoView({ behavior: "smooth", block: "nearest" });
      const fehlend = ["mieter1"].filter(k => !v[k]).length;
      setMsg(fehlend
        ? "Mietvertrag abgelegt und ausgelesen. Nicht erkannte Felder bitte von Hand nachtragen."
        : "Mietvertrag abgelegt und ausgelesen \u2013 bitte kurz gegenpruefen und \u201eAuswahl best\u00e4tigen\u201c klicken.");
    } catch (e) {
      alert("Fehler beim Auswerten: " + e.message);
    }
    btn.disabled = false; btn.textContent = "Zusammenf\u00fcgen, Ablegen und Auswerten";
  });

  $("mv-cancel").addEventListener("click", () => {
    mvFiles = []; mvNameTouched = false;
    $("mv-vertrag").value = "";
    $("mv-pages").innerHTML = "";
    $("mv-name").value = "";
    $("mv-control").classList.add("hidden");
    $("mv-fields").classList.add("hidden");
  });

  $("mv-open").addEventListener("click", async () => {
    if (!mvDocId) return;
    try { await api("/api/documents/" + mvDocId + "/open", { method: "POST" }); }
    catch (e) { alert("Fehler beim \u00d6ffnen: " + e.message); }
  });

  // "Auswahl bestaetigen": alles klappt zu, Flaechen-und-Raeume-Stufe oeffnet sich
  $("form-tenant").addEventListener("submit", e => {
    e.preventDefault();
    if (!mvDocId) {
      alert("Bitte zuerst den Mietvertrag zusammenf\u00fcgen, ablegen und auswerten.");
      return;
    }
    $("mv-code-wrap").classList.add("hidden");
    $("mv-drop").classList.add("hidden");
    $("mv-done").classList.add("hidden");
    $("mv-fields").classList.add("hidden");
    mvObjektLaden();
    $("mv-objekt").classList.remove("hidden");
    $("mv-objekt").scrollIntoView({ behavior: "smooth", block: "nearest" });
    setMsg("Stammdaten \u00fcbernommen. Jetzt die Immobilie verkn\u00fcpfen (nur Immobilien im Leerstand stehen zur Auswahl).");
  });

  // ---- Stufe: Immobilie verknuepfen (nur Leerstand) ----
  async function mvObjektLaden() {
    const sel = $("mv-objekt-select");
    const props = await api("/api/properties");
    const vermietet = new Set(props.filter(p => p.mieter_id).map(p => p.id));
    sel.innerHTML = "";
    const opt0 = document.createElement("option");
    opt0.value = ""; opt0.textContent = "\u2013 keine Verkn\u00fcpfung \u2013";
    sel.appendChild(opt0);
    props.filter(p => !vermietet.has(p.id)).forEach(p => {
      const o = document.createElement("option");
      o.value = p.id;
      o.textContent = p.code + " \u00b7 " + [p.address, [p.plz, p.city].filter(Boolean).join(" ")].filter(Boolean).join(", ");
      sel.appendChild(o);
    });
    if (!$("mv-einzug").value) $("mv-einzug").value = todayStr();
  }
  $("mv-objekt-zurueck").addEventListener("click", () => {
    $("mv-objekt").classList.add("hidden");
    $("mv-fields").classList.remove("hidden");
    $("mv-fields").scrollIntoView({ behavior: "smooth", block: "nearest" });
  });
  $("mv-objekt-weiter").addEventListener("click", () => {
    $("mv-objekt").classList.add("hidden");
    $("mv-verhaeltnis").classList.remove("hidden");
    $("mv-verhaeltnis").scrollIntoView({ behavior: "smooth", block: "nearest" });
    setMsg("Immobilie \u00fcbernommen. Jetzt das Mietverh\u00e4ltnis pflegen.");
  });

  // ---- Stufe: Mietverhaeltnis ----
  $("mv-laufzeit").addEventListener("change", () => {
    $("mv-mietende-wrap").classList.toggle("hidden", $("mv-laufzeit").value !== "befristet");
  });
  function mvWarmmieteBetrag() {
    const k = parseFloat(($("mv-kaltmiete").value || "").replace(",", "."));
    return isNaN(k) ? null : k;
  }
  function mvWarmmieteRechnen() {
    const k = parseFloat(($("mv-kaltmiete").value || "").replace(",", "."));
    const b = parseFloat(($("mv-betriebskosten").value || "").replace(",", "."));
    if (isNaN(k) && isNaN(b)) { $("mv-warmmiete").value = ""; return; }
    $("mv-warmmiete").value = ((isNaN(k) ? 0 : k) + (isNaN(b) ? 0 : b)).toFixed(2).replace(".", ",");
  }
  $("mv-kaltmiete").addEventListener("input", mvWarmmieteRechnen);
  $("mv-betriebskosten").addEventListener("input", mvWarmmieteRechnen);

  function mvStaffelZeile(von, bis, miete) {
    const tr = document.createElement("tr");
    const td1 = document.createElement("td");
    const inVon = document.createElement("input"); inVon.type = "date"; inVon.className = "mv-staffel-von";
    if (von) inVon.value = von;
    td1.appendChild(inVon);
    const td2 = document.createElement("td");
    const inBis = document.createElement("input"); inBis.type = "date"; inBis.className = "mv-staffel-bis";
    if (bis) inBis.value = bis;
    td2.appendChild(inBis);
    const td3 = document.createElement("td");
    const inM = document.createElement("input"); inM.inputMode = "decimal"; inM.className = "mv-staffel-miete";
    if (miete != null) inM.value = miete;
    td3.appendChild(inM);
    const td4 = document.createElement("td");
    const del = document.createElement("button"); del.type = "button"; del.className = "btn danger";
    del.textContent = "\u2718"; del.title = "Zeitraum l\u00f6schen";
    del.addEventListener("click", () => tr.remove());
    td4.appendChild(del);
    tr.append(td1, td2, td3, td4);
    return tr;
  }
  $("mv-staffel-add").addEventListener("click", () => {
    document.querySelector("#mv-staffel tbody").appendChild(mvStaffelZeile());
  });
  $("mv-hoehe").addEventListener("change", () => {
    const box = $("mv-staffel-box");
    if ($("mv-hoehe").value === "Staffelmiete") {
      box.classList.remove("hidden");
      if (!document.querySelector("#mv-staffel tbody tr")) {
        document.querySelector("#mv-staffel tbody").appendChild(mvStaffelZeile());
      }
    } else {
      box.classList.add("hidden");
    }
  });

  $("mv-verhaeltnis-zurueck").addEventListener("click", () => {
    $("mv-verhaeltnis").classList.add("hidden");
    $("mv-objekt").classList.remove("hidden");
    $("mv-objekt").scrollIntoView({ behavior: "smooth", block: "nearest" });
  });
  $("mv-verhaeltnis-weiter").addEventListener("click", () => {
    if (!$("mv-mietbeginn").value) { alert("Bitte den Beginn des Mietverh\u00e4ltnisses angeben."); return; }
    if ($("mv-laufzeit").value === "befristet" && !$("mv-mietende").value) {
      alert("Bitte das Ende des Mietverh\u00e4ltnisses angeben (befristeter Mietvertrag).");
      return;
    }
    if (!mvWarmmieteBetrag()) { alert("Bitte die Kaltmiete angeben."); return; }
    $("mv-verhaeltnis").classList.add("hidden");
    $("mv-flaechen").classList.remove("hidden");
    $("mv-flaechen").scrollIntoView({ behavior: "smooth", block: "nearest" });
    setMsg("Mietverh\u00e4ltnis \u00fcbernommen. Jetzt die Fl\u00e4chen und R\u00e4ume pflegen.");
  });

  $("mv-flaechen-zurueck").addEventListener("click", () => {
    $("mv-flaechen").classList.add("hidden");
    $("mv-verhaeltnis").classList.remove("hidden");
    $("mv-verhaeltnis").scrollIntoView({ behavior: "smooth", block: "nearest" });
  });

  $("mv-flaechen-save").addEventListener("click", () => {
    if (!$("m-flur1").value.trim()) {
      alert("Bitte mindestens das erste Flur / Flurst\u00fcck angeben (Pflichtangabe).");
      return;
    }
    const gs = parseFloat(($("m-grundstueck").value || "").replace(",", "."));
    const wf = parseFloat(($("m-wohnflaeche").value || "").replace(",", "."));
    if (!isNaN(gs) && !isNaN(wf) && wf >= gs) {
      alert("Die Grundst\u00fccksfl\u00e4che muss gr\u00f6\u00dfer sein als die Wohnfl\u00e4che. Bitte pr\u00fcfen.");
      return;
    }
    $("mv-flaechen").classList.add("hidden");
    $("mv-sonstige").classList.remove("hidden");
    $("mv-sonstige").scrollIntoView({ behavior: "smooth", block: "nearest" });
    setMsg("Fl\u00e4chen gespeichert. Jetzt optional sonstige Unterlagen einspielen \u2013 oder \u201eMieter anlegen\u201c.");
  });

  $("mv-sonstige-zurueck").addEventListener("click", () => {
    $("mv-sonstige").classList.add("hidden");
    $("mv-verhaeltnis").classList.remove("hidden");
    $("mv-verhaeltnis").scrollIntoView({ behavior: "smooth", block: "nearest" });
  });

  const mvSonsRedraw = () => renderDocPages(mvSonsFiles, $("mv-sonstige-pages"), mvSonsRedraw);

  function onMvSonsFiles(files) {
    mvSonsFiles = files;
    mvSonsNameTouched = false;
    $("mv-sonstige-name").value = "";
    $("mv-sonstige-name").placeholder = "KI liest die Unterlage ... (einen Moment)";
    mvSonsRedraw();
    $("mv-sonstige-drop").classList.add("hidden");
    $("mv-sonstige-control").classList.toggle("hidden", !files.length);
    if (!files.length) return;
    const fd = new FormData();
    mvSonsFiles.forEach(f => fd.append("files", f));
    fd.append("code", $("mv-code").value);
    api("/api/tenants/sonstige-vorschlag", { method: "POST", body: fd }).then(r => {
      if (!mvSonsNameTouched) $("mv-sonstige-name").value = r.dateiname || (($("mv-code").value || "MV00") + "_Sonstige Unterlage_Unterlage_" + todayDe());
      $("mv-sonstige-name").placeholder = "";
      if (r.hinweis) setMsg(r.hinweis);
    }).catch(e => {
      $("mv-sonstige-name").placeholder = "";
      setMsg("KI-Vorschlag fehlgeschlagen (" + e.message + ") \u2013 Dateiname bitte von Hand eintragen.");
    });
  }
  wireDrop($("mv-sonstige-drop"), $("mv-sonstige-files"), onMvSonsFiles);
  $("mv-sonstige-name").addEventListener("input", () => { mvSonsNameTouched = true; });

  $("mv-sonstige-ablegen-btn").addEventListener("click", async () => {
    if (!mvSonsFiles.length) { alert("Bitte zuerst eine Unterlage einwerfen."); return; }
    if (!$("mv-sonstige-name").value.trim()) { alert("Bitte einen Dateinamen angeben."); return; }
    const btn = $("mv-sonstige-ablegen-btn");
    btn.disabled = true; btn.textContent = "Ablegen ...";
    try {
      const fd = new FormData();
      mvSonsFiles.forEach(f => fd.append("files", f));
      fd.append("code", $("mv-code").value);
      fd.append("dateiname", $("mv-sonstige-name").value.trim());
      const r = await api("/api/tenants/sonstige-ablegen", { method: "POST", body: fd });
      mvSonstigeDocIds.push(r.doc_id);
      const li = document.createElement("li");
      li.textContent = "\u2713 abgelegt: " + r.ablage_name;
      $("mv-sonstige-list").appendChild(li);
      mvSonsFiles = []; mvSonsNameTouched = false;
      $("mv-sonstige-files").value = "";
      $("mv-sonstige-pages").innerHTML = "";
      $("mv-sonstige-name").value = "";
      $("mv-sonstige-control").classList.add("hidden");
      $("mv-sonstige-drop").classList.remove("hidden");
      setMsg("Unterlage abgelegt. Die n\u00e4chste kann eingeworfen werden \u2013 oder \u201eMieter anlegen\u201c.");
    } catch (e) {
      alert("Fehler beim Ablegen: " + e.message);
    }
    btn.disabled = false; btn.textContent = "Datei ablegen";
  });

  $("mv-sonstige-cancel").addEventListener("click", () => {
    mvSonsFiles = []; mvSonsNameTouched = false;
    $("mv-sonstige-files").value = "";
    $("mv-sonstige-pages").innerHTML = "";
    $("mv-sonstige-name").value = "";
    $("mv-sonstige-control").classList.add("hidden");
    $("mv-sonstige-drop").classList.remove("hidden");
  });

  function mvFlowZuruecksetzen() {
    mvFiles = []; mvDocId = null; mvNameTouched = false;
    mvSonsFiles = []; mvSonsNameTouched = false; mvSonstigeDocIds = [];
    $("mv-vertrag").value = "";
    $("mv-pages").innerHTML = "";
    $("mv-name").value = "";
    $("mv-control").classList.add("hidden");
    $("mv-done").classList.add("hidden");
    $("mv-drop").classList.remove("hidden");
    $("mv-code-wrap").classList.remove("hidden");
    $("mv-fields").classList.add("hidden");
    ["mv-geb1","mv-gort1","mv-tel1","mv-email1","mv-geb2","mv-gort2","mv-tel2","mv-email2"].forEach(id => { $(id).value = ""; });
    $("mv-objekt").classList.add("hidden");
    $("mv-einzug").value = "";
    $("mv-verhaeltnis").classList.add("hidden");
    $("mv-mietbeginn").value = ""; $("mv-mietende").value = "";
    $("mv-laufzeit").value = "unbefristet"; $("mv-mietende-wrap").classList.add("hidden");
    $("mv-kaltmiete").value = ""; $("mv-betriebskosten").value = ""; $("mv-warmmiete").value = "";
    $("mv-kaution").value = ""; $("mv-hoehe").value = ""; $("mv-staffel-box").classList.add("hidden");
    document.querySelector("#mv-staffel tbody").innerHTML = "";
    $("mv-flaechen").classList.add("hidden");
    ["m-flur1","m-flur2","m-grundstueck","m-wohnflaeche","m-zimmer","m-kueche","m-bad","m-wohnraum","m-windfang","m-terrasse","m-garagen"].forEach(id => { $(id).value = ""; });
    $("mv-sonstige").classList.add("hidden");
    $("mv-sonstige-drop").classList.remove("hidden");
    $("mv-sonstige-control").classList.add("hidden");
    $("mv-sonstige-pages").innerHTML = "";
    $("mv-sonstige-name").value = "";
    $("mv-sonstige-list").innerHTML = "";
    $("form-tenant").reset();
  }

  $("btn-show-tenant-form").addEventListener("click", async () => {
    $("form-tenant").classList.toggle("hidden");
    const offen = !$("form-tenant").classList.contains("hidden");
    // Button-Tausch an gleicher Stelle: offen -> "Erfassung abbrechen", zu -> "+ Neuer Mieter"
    $("btn-show-tenant-form").classList.toggle("hidden", offen);
    $("btn-tenant-abbruch").classList.toggle("hidden", !offen);
    if (!offen) return;
    mvFlowZuruecksetzen();
    // Code automatisch: MV01 bei leerer Liste, sonst fortlaufend
    const tenants = await api("/api/tenants");
    let n = 1;
    const codes = tenants.map(t => t.code).filter(Boolean).sort();
    if (codes.length) n = parseInt(codes[codes.length - 1].replace(/\D/g, ""), 10) + 1;
    $("mv-code").value = "MV" + String(n).padStart(2, "0");
  });

  $("btn-tenant-abbruch").addEventListener("click", () => {
    $("form-tenant").classList.add("hidden");
    $("btn-tenant-abbruch").classList.add("hidden");
    $("btn-show-tenant-form").classList.remove("hidden");
    mvFlowZuruecksetzen();
  });

  // ---- Abschluss: Mieter anlegen ----
  $("mv-sonstige-save").addEventListener("click", async () => {
    if (mvSonsFiles.length) {
      alert("Es liegt noch eine nicht abgelegte Unterlage bereit. Bitte zuerst \u201eDatei ablegen\u201c klicken oder \u00fcber \u201eAuswahl l\u00f6schen\u201c verwerfen.");
      return;
    }
    if (!$("mv-mieter1").value.trim()) { alert("Bitte Mieter 1 (Vor- und Zuname) angeben."); return; }
    try {
      const fd = new FormData();
      fd.append("code", $("mv-code").value);
      fd.append("mieter1", $("mv-mieter1").value || "");
      fd.append("mieter2", $("mv-mieter2").value || "");
      fd.append("mietvertrag_doc_id", mvDocId || 0);
      fd.append("sonstige_doc_ids", mvSonstigeDocIds.join(","));
      fd.append("property_id", $("mv-objekt-select").value || "");
      fd.append("einzugsdatum", $("mv-einzug").value || "");
      fd.append("mietbeginn", $("mv-mietbeginn").value || "");
      fd.append("mietende", $("mv-laufzeit").value === "befristet" ? ($("mv-mietende").value || "") : "");
      fd.append("kaltmiete", $("mv-kaltmiete").value || "");
      fd.append("betriebskosten", $("mv-betriebskosten").value || "");
      fd.append("kaution", $("mv-kaution").value || "");
      fd.append("mieterhoehung", $("mv-hoehe").value || "");
      fd.append("phone", $("mv-tel1").value.trim());
      fd.append("email", $("mv-email1").value.trim());
      fd.append("phone2", $("mv-tel2").value.trim());
      fd.append("email2", $("mv-email2").value.trim());
      fd.append("geburtsdatum", $("mv-geb1").value || "");
      fd.append("geburtsort", $("mv-gort1").value.trim());
      fd.append("geburtsdatum2", $("mv-geb2").value || "");
      fd.append("geburtsort2", $("mv-gort2").value.trim());
      fd.append("staffelmieten", JSON.stringify(
        [...document.querySelectorAll("#mv-staffel tbody tr")].map(tr => ({
          von: tr.querySelector(".mv-staffel-von")?.value || "",
          bis: tr.querySelector(".mv-staffel-bis")?.value || "",
          kaltmiete: tr.querySelector(".mv-staffel-miete")?.value || "",
        })).filter(ze => ze.von || ze.bis || ze.kaltmiete)
      ));
      fd.append("flur1", $("m-flur1").value || "");
      fd.append("flur2", $("m-flur2").value || "");
      fd.append("grundstueck_flaeche", $("m-grundstueck").value || "");
      fd.append("wohnflaeche", $("m-wohnflaeche").value || "");
      fd.append("zimmer", $("m-zimmer").value || "");
      fd.append("garagenstellplaetze", $("m-garagen").value || "");
      fd.append("raeume", JSON.stringify([
        { raum: "K\u00fcche", flaeche: parseFloat(($("m-kueche").value || "").replace(",", ".")) },
        { raum: "Bad", flaeche: parseFloat(($("m-bad").value || "").replace(",", ".")) },
        { raum: "Wohnraum", flaeche: parseFloat(($("m-wohnraum").value || "").replace(",", ".")) },
        { raum: "Windfang", flaeche: parseFloat(($("m-windfang").value || "").replace(",", ".")) },
        { raum: "Terrasse", flaeche: parseFloat(($("m-terrasse").value || "").replace(",", ".")) },
      ].filter(r => !isNaN(r.flaeche))));
      await api("/api/tenants", { method: "POST", body: fd });
      $("form-tenant").classList.add("hidden");
      mvFlowZuruecksetzen();
      await loadTenants();
    } catch (err) { alert("Fehler: " + err.message); }
  });

  async function openTenantDetail(id) {
    try {
      const d = await api("/api/tenants/" + id + "/detail");
      const modal = $("tenant-modal");
      $("td-name").textContent = d.tenant.name;
      const info = $("td-info");
      info.innerHTML = "";
      [
        ["E-Mail", d.tenant.email], ["Telefon", d.tenant.phone],
        ["Aktive Verträge", d.leases.filter(l => l.status === "aktiv").length],
        ["Soll-Miete/Monat", eur(d.expected_monthly)],
        ["Eingegangen " + (d.year || ""), eur(d.payments.reduce((a, p) => a + p.amount, 0))]
      ].forEach(([label, value]) => {
        const card = document.createElement("div");
        card.className = "card small";
        card.innerHTML = "<h3></h3><p></p>";
        card.querySelector("h3").textContent = label;
        card.querySelector("p").textContent = value;
        info.appendChild(card);
      });
      // Kontaktdaten + Immobilienbezug sauber aufbereiten
      d.kontakt = [d.phone, d.email].filter(Boolean).join(" \u00b7 ") || "\u2013";
      d.immobilienbezug = d.property_code || "\u2013";
      ul.innerHTML = "";
      d.months.forEach(m => {
        const cell = document.createElement("div");
        cell.className = "month-cell " + (m.state === "future" ? "future" : m.state);
        cell.textContent = ("JFMAMJJASOND")[m.month - 1];
        cell.title = (m.state === "ok" ? "Mieteingang " : (m.state === "missing" ? "Fehlt: " : (m.state === "future" ? "kommt: " : ""))) +
          (m.state === "ok" ? eur(m.received) : (m.state === "missing" ? eur(m.expected - (m.received || 0)) : ""));
        ul.appendChild(cell);
      });
      fill("td-leases", d.leases, [
        r => r.code, r => r.unit_code, r => r.start_date || "–", r => r.end_date || "–",
        r => eur(r.rent_net), r => eur(r.rent_nk), r => statusBadge(r.status)
      ]);
      fill("td-payments", d.payments, [
        r => r.buchungs_id || "–", r => r.date, r => r.bereich || "Vermietung",
        r => r.kind || "–", r => r.zahler || "–", r => r.fuer_monat || "–",
        r => eur(r.amount), r => statusBadge(r.status)
      ]);
      modal.classList.remove("hidden");
    } catch (e) { alert("Fehler: " + e.message); }
  }
  $("td-close").addEventListener("click", () => $("tenant-modal").classList.add("hidden"));

  // ---- Mieter bearbeiten (Stift in der Tabelle) ----
  document.querySelectorAll("#tbl-tenants .mv-stift").forEach(btn => {
    btn.addEventListener("click", () => tenantBearbeiten(parseInt(btn.dataset.id, 10)));
  });
  async function tenantBearbeiten(id) {
    const d = await api("/api/tenants/" + id + "/detail");
    const m = $("tenant-edit-modal");
    $("te-name").value = d.tenant.name || "";
    $("te-name2").value = d.tenant.name2 || "";
    $("te-phone").value = d.tenant.phone || "";
    $("te-email").value = d.tenant.email || "";
    $("te-objekt").value = d.tenant.property_id || "";
    $("te-einzug").value = d.tenant.einzugsdatum || "";
    $("te-auszug").value = d.tenant.auszugsdatum || "";
    $("te-mietbeginn").value = d.tenant.mietbeginn || "";
    $("te-mietende").value = d.tenant.mietende || "";
    $("te-kaltmiete").value = d.tenant.kaltmiete || "";
    $("te-betriebskosten").value = d.tenant.betriebskosten || "";
    $("te-kaution").value = d.tenant.kaution || "";
    $("te-hoehe").value = d.tenant.mieterhoehung || "";
    $("te-staffel").value = d.tenant.staffelmieten || "";
    m.dataset.id = id;
    m.classList.add("open");
  }
  $("te-close").addEventListener("click", () => $("tenant-edit-modal").classList.add("hidden"));
  $("te-save").addEventListener("click", async () => {
    const id = $("tenant-edit-modal").dataset.id;
    const body = {
      name: $("te-name").value.trim(),
      name2: $("te-name2").value.trim(),
      phone: $("te-phone").value.trim(),
      email: $("te-email").value.trim(),
      property_id: $("te-objekt").value || null,
      einzugsdatum: $("te-einzug").value || null,
      auszugsdatum: $("te-auszug").value || null,
      mietbeginn: $("te-mietbeginn").value || null,
      mietende: $("te-mietende").value || null,
      kaltmiete: $("te-kaltmiete").value || null,
      betriebskosten: $("te-betriebskosten").value || null,
      kaution: $("te-kaution").value || null,
      mieterhoehung: $("te-hoehe").value || null,
      staffelmieten: $("te-staffel").value || null,
    };
    const r = await fetch("/api/tenants/" + id, {
      method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (!r.ok) { alert("Fehler beim Speichern."); return; }
    $("tenant-edit-modal").classList.add("hidden");
    await loadTenants();
  });

  // ---------------------------------------------------------------- Verträge & Zahlungen
  async function loadLeases() {
    const leases = await api("/api/leases");
    fill("tbl-leases", leases, [
      r => r.code, r => r.unit_code, r => r.tenant_name,
      r => r.start_date || "–", r => r.end_date || "–",
      r => eur(r.rent_net), r => eur(r.rent_nk), r => statusBadge(r.status)
    ]);
  }

  // ---------------------------------------------------------------- Aufgaben
  async function loadTasks() {
    const rows = await api("/api/tasks");
    const ul = $("task-list");
    ul.innerHTML = "";
    if (!rows.length) { ul.innerHTML = "<li><span class='muted'>Keine Aufgaben – alles erledigt.</span></li>"; return; }
    rows.forEach(t => {
      const li = document.createElement("li");
      if (t.done) li.classList.add("done");
      const cb = document.createElement("input");
      cb.type = "checkbox"; cb.checked = !!t.done;
      cb.addEventListener("change", async () => { await api("/api/tasks/" + t.id + "/toggle", { method: "PATCH" }); await loadTasks(); });
      const title = document.createElement("span"); title.className = "title"; title.textContent = t.title;
      const due = document.createElement("span"); due.className = "due"; due.textContent = t.due_date ? "fällig " + t.due_date : "";
      const del = document.createElement("button"); del.className = "del"; del.textContent = "🗑";
      del.addEventListener("click", async () => { await api("/api/tasks/" + t.id, { method: "DELETE" }); await loadTasks(); });
      li.append(cb, title, due, del);
      ul.appendChild(li);
    });
  }
  $("form-task").addEventListener("submit", async e => {
    e.preventDefault();
    await api("/api/tasks", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: $("k-title").value, due_date: $("k-due").value || null })
    });
    $("k-title").value = ""; $("k-due").value = "";
    await loadTasks();
  });

  // ---------------------------------------------------------------- KI-Eingang
  const FOLDERS_GELD = [["06", "Rechnungen"], ["07", "Versicherungen"]];
  const FOLDERS_OHNE = [["01", "Urkunden"], ["02", "Objektdokumentation"], ["04", "Ausschreibungen"], ["05", "Mietverhältnisse / Mietakten"]];
  const folderSelect = $("f-folder");
  let classification = null;
  function setClassification(cls) {
    classification = cls;
    $("cls-money").classList.toggle("active", cls === "geld");
    $("cls-nomoney").classList.toggle("active", cls === "ohne");
    folderSelect.innerHTML = "";
    (cls === "geld" ? FOLDERS_GELD : FOLDERS_OHNE).forEach(([code, label]) => {
      const o = document.createElement("option"); o.value = code; o.textContent = label;
      folderSelect.appendChild(o);
    });
    $("f-check-row").classList.toggle("hidden", cls !== "geld");
    if (cls !== "geld") { $("f-steuerlich").checked = false; $("f-nk_relevant").checked = false; }
  }
  $("cls-money").addEventListener("click", () => setClassification("geld"));
  $("cls-nomoney").addEventListener("click", () => setClassification("ohne"));

  const aiMessage = $("ai-message");
  let currentDocId = null;
  let currentSuggestedName = "";

  function setMsg(text, isError) {
    aiMessage.textContent = text || "";
    aiMessage.classList.toggle("error", !!isError);
  }

  function setAiStatus(el, ok, head, sub) {
    el.classList.remove("ok", "bad");
    el.classList.add(ok ? "ok" : "bad");
    el.innerHTML = "";
    const b = document.createElement("span");
    b.className = "st-badge";
    b.textContent = ok ? "\u2714" : "\u2718";
    const t = document.createElement("span");
    t.className = "st-head";
    t.textContent = head;
    el.append(b, t);
    if (sub) {
      const u = document.createElement("span");
      u.className = "st-sub";
      u.textContent = sub;
      el.append(u);
    }
  }

  async function refreshAiStatus() {
    const el = $("ai-status");
    el.textContent = "Pr\u00fcfe KI-Status ...";
    try {
      const s = await api("/api/ai/status");
      const v = "App v" + (s.app_version || "1.6.3") + (s.ollama_version ? " \u00b7 Ollama v" + s.ollama_version : "");
      if (!s.ollama_running) {
        setAiStatus(el, false, "OLLAMA-Problem", v + " \u2013 Ollama l\u00e4uft nicht. Bitte Ollama starten (Startmen\u00fc \u2192 Ollama).");
      } else if (!s.model_available) {
        setAiStatus(el, false, "OLLAMA-Problem", v + " \u2013 Modell fehlt. In der Konsole ausf\u00fchren: ollama pull llama3.2:3b");
      } else {
        setAiStatus(el, true, "KI OLLAMA", v);
      }
    } catch (e) {
      setAiStatus(el, false, "OLLAMA-Problem", "Status konnte nicht gepr\u00fcft werden: " + e.message);
    }
  }

  let aiQueue = [];
  let combineFiles = [];
  let currentFileUrl = null;

  function fileKind(name) {
    const ext = "." + ((name || "").split(".").pop() || "").toLowerCase();
    if ([".mp4", ".webm"].includes(ext)) return "video";
    if ([".mov", ".avi", ".mkv", ".wmv"].includes(ext)) return "video-extern";
    if ([".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".heic", ".tif", ".tiff"].includes(ext)) return "image";
    if (ext === ".pdf") return "pdf";
    return "other";
  }

  function renderPreview(box, url, name) {
    const kind = fileKind(name);
    box.innerHTML = "";
    if (kind === "pdf") {
      const fr = document.createElement("iframe");
      fr.src = url; fr.className = "preview-frame";
      box.appendChild(fr);
    } else if (kind === "image") {
      const im = document.createElement("img");
      im.src = url; im.className = "preview-img";
      box.appendChild(im);
    } else if (kind === "video") {
      const v = document.createElement("video");
      v.src = url; v.className = "preview-video"; v.controls = true;
      box.appendChild(v);
    } else if (kind === "video-extern") {
      box.innerHTML = "<p class='muted'>" + name + " \u2013 dieses Videoformat kann das Fenster nicht abspielen. \u{1F4C2} \u00d6ffnen spielt es im Windows-Programm ab.</p>";
    } else {
      box.innerHTML = "<p class='muted'>" + name + " \u2013 Vorschau f\u00fcr diesen Dateityp nicht m\u00f6glich.</p>";
    }
  }

  function clearPreview() {
    if (currentFileUrl) { URL.revokeObjectURL(currentFileUrl); currentFileUrl = null; }
    $("ai-preview-panel").classList.add("hidden");
    $("ai-preview-box").innerHTML = "<span class='muted'>Keine Datei ausgew\u00e4hlt</span>";
  }

  async function handleFiles(files) {
    files = (files || []).filter(Boolean);
    if (!files.length) return;
    combineFiles = files;
    $("ai-filelist").textContent = files.map(f => f.name).join(" \u00b7 ");
    $("ai-preview-panel").classList.remove("hidden");
    if (currentFileUrl) URL.revokeObjectURL(currentFileUrl);
    currentFileUrl = URL.createObjectURL(files[0]);
    renderPreview($("ai-preview-box"), currentFileUrl, files[0].name);
    if (files.length > 1) {
      $("combine-count").textContent = String(files.length);
      $("ai-combine-panel").classList.remove("hidden");
      setMsg("Mehrere Dateien ausgew\u00e4hlt \u2013 zusammenf\u00fcgen oder verwerfen?");
    } else {
      await processSingleFile(files[0]);
    }
  }

  $("ai-dropzone").addEventListener("dragover", e => { e.preventDefault(); $("ai-dropzone").classList.add("drag"); });
  $("ai-dropzone").addEventListener("dragleave", () => $("ai-dropzone").classList.remove("drag"));
  $("ai-dropzone").addEventListener("drop", e => {
    e.preventDefault();
    $("ai-dropzone").classList.remove("drag");
    handleFiles([...e.dataTransfer.files]);
  });

  $("ai-file").addEventListener("change", () => handleFiles([...$("ai-file").files]));

  async function fillAiPropertySelect() {
    const sel = $("f-property");
    sel.innerHTML = "";
    try {
      const props = await api("/api/properties");
      props.forEach(pr => {
        const o = document.createElement("option");
        o.value = pr.id; o.textContent = pr.code + " \u00b7 " + pr.name;
        sel.appendChild(o);
      });
    } catch (e) {}
  }

  function showProposal(p) {
    currentDocId = p.id;
    currentProposal = p;
    const typ = (p.doc_type || "").toLowerCase();
    const geldNahe = p.amount != null || ["06", "07"].includes(p.folder)
      || typ.includes("rechnung") || typ.includes("versicherung") || typ.includes("invoice");
    setClassification(geldNahe ? "geld" : "ohne");
    const bekannt = FOLDERS_GELD.some(([c]) => c === p.folder) || FOLDERS_OHNE.some(([c]) => c === p.folder);
    if (bekannt) folderSelect.value = p.folder;
    $("f-title").value = p.title || "";
    $("f-creditor").value = p.creditor || "";
    $("f-doc_date").value = p.doc_date || "";
    $("f-filename").value = p.suggested_filename || "";
    $("f-steuerlich").checked = false;
    $("f-nk_relevant").checked = false;
    $("ai-form").classList.remove("hidden");
    $("ai-book").classList.add("hidden");
    fillLeaseBox(p);
    const fname = p.suggested_filename || "";
    setMsg("\u{1F916} Ollama hat '" + fname + "' gelesen \u2013 hier ist mein Verbuchungsvorschlag. Gr\u00fcner Rahmen = bereit zum Verbuchen.");
  }

  async function fillLeaseBox(p) {
    const box = $("f-lease-box");
    const typ = (p.doc_type || "").toLowerCase();
    const istVertrag = typ.includes("vertrag") || typ.includes("mieter") || p.folder === "05";
    if (!istVertrag) { box.classList.add("hidden"); return; }
    box.classList.remove("hidden");
    const selT = $("f-mieter"), selU = $("f-unit");
    selT.innerHTML = ""; selU.innerHTML = "";
    const neu = document.createElement("option");
    neu.value = "__neu__"; neu.textContent = "Neuer Mieter";
    selT.appendChild(neu);
    try {
      (await api("/api/tenants")).forEach(t => {
        const o = document.createElement("option");
        o.value = t.name; o.textContent = t.name;
        selT.appendChild(o);
      });
      (await api("/api/units")).forEach(u => {
        const o = document.createElement("option");
        o.value = u.id; o.textContent = u.code + " · " + u.label + (u.status === "frei" ? "" : " (belegt)");
        selU.appendChild(o);
      });
    } catch (e) {}
  }

  function proposalMsg(p, extra) {
    return (p.combined ? "\u2709 Zusammengefügt. " : "") +
      (p.attachments ? "\u2709 " + p.attachments + " Anhang/Anhänge abgelegt. " : "") +
      (extra || "");
  }

  async function processSingleFile(file) {
    const fd = new FormData();
    fd.append("files", file);
    const p = await api("/api/ai/extract", { method: "POST", body: fd });
    showProposal(p);
    setMsg(proposalMsg(p, "\u25AA " + file.name + ": "));
  }

  async function processNextInQueue() {
    if (!aiQueue.length) { setMsg("\u2714 Alle Dateien bearbeitet."); return; }
    const f = aiQueue.shift();
    try { await processSingleFile(f); }
    catch (e) { setMsg("Fehler bei " + f.name + ": " + e.message, true); }
  }

  $("btn-combine-yes").addEventListener("click", async () => {
    $("ai-combine-panel").classList.add("hidden");
    setMsg("KI liest aus ... (beim ersten Mal einige Minuten)");
    try {
      const fd = new FormData();
      combineFiles.forEach(f => fd.append("files", f));
      const p = await api("/api/ai/extract", { method: "POST", body: fd });
      showProposal(p);
      setMsg(proposalMsg(p, ""));
    } catch (e) { setMsg("Fehler: " + e.message, true); }
  });

  $("btn-combine-cancel").addEventListener("click", () => {
    $("ai-combine-panel").classList.add("hidden");
    $("ai-file").value = "";
    $("ai-filelist").textContent = "";
    combineFiles = [];
    clearPreview();
    setMsg("Verworfen \u2013 nichts verarbeitet.");
  });

  async function viewInboxFile(name) {
    $("ai-preview-panel").classList.remove("hidden");
    renderPreview($("ai-preview-box"), "/api/inbox/file?name=" + encodeURIComponent(name), name);
  }

  $("ai-approve").addEventListener("click", async () => {
    if (!currentDocId) return;
    try {
      await api("/api/documents/" + currentDocId + "/approve", {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          folder: folderSelect.value,
          doc_type: currentProposal ? (currentProposal.doc_type || "Dokument") : "Dokument",
          title: $("f-title").value,
          creditor: $("f-creditor").value || null,
          amount: currentProposal && currentProposal.amount != null ? currentProposal.amount : null,
          doc_date: $("f-doc_date").value || null,
          filename: $("f-filename").value || null,
          steuerlich: $("f-steuerlich").checked,
          nk_relevant: $("f-nk_relevant").checked,
          property_id: $("f-property").value ? parseInt($("f-property").value, 10) : null,
          mieter_name: !$("f-lease-box").classList.contains("hidden") && $("f-mieter").value
            ? ($("f-mieter").value === "__neu__" ? ($("f-mieter-neu").value || null) : $("f-mieter").value)
            : null,
          mieter_neu: !$("f-lease-box").classList.contains("hidden") && $("f-mieter").value === "__neu__",
          unit_id: !$("f-lease-box").classList.contains("hidden") && $("f-unit").value
            ? parseInt($("f-unit").value, 10) : null
        })
      });

      if (folderSelect.value === "06") $("ai-book").classList.remove("hidden");
      setMsg("\u2714 Eingepflegt." +
        (folderSelect.value === "06" ? " Tipp: Als Kosten verbuchen (gr\u00fcner Button)." : ""));
      if (aiQueue.length) { await processNextInQueue(); }
      else { $("ai-file").value = ""; clearPreview(); loadInboxWarning(); }
    } catch (e) { setMsg("Fehler beim Einpflegen: " + e.message, true); }
  });

  $("ai-book").addEventListener("click", async () => {
    if (!currentDocId) return;
    try {
      const propId = $("f-property").value ? parseInt($("f-property").value, 10) : null;
      await api("/api/documents/" + currentDocId + "/book-as-cost", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ property_id: propId })
      });
      setMsg("\u2714 Rechnung wurde als Kosten verbucht \u2013 zu sehen unter Kosten.");
      $("ai-book").classList.add("hidden");
      $("ai-file").value = "";
    } catch (e) { setMsg("Fehler beim Verbuchen: " + e.message, true); }
  });

  $("ai-reject").addEventListener("click", async () => {
    if (!currentDocId) return;
    try {
      await api("/api/documents/" + currentDocId + "/reject", { method: "PATCH" });
      setMsg("Dokument wurde verworfen.");
      $("ai-form").classList.add("hidden");
      if (aiQueue.length) { await processNextInQueue(); }
      else { $("ai-file").value = ""; clearPreview(); loadInboxWarning(); }
    } catch (e) { setMsg("Fehler beim Verwerfen: " + e.message, true); }
  });

  async function loadInboxWarning() {
    const box = $("ai-inbox-warning");
    let files = [];
    try { files = await api("/api/inbox"); } catch (e) { return; }
    if (!files.length) { box.classList.add("hidden"); box.innerHTML = ""; return; }
    box.classList.remove("hidden");
    box.innerHTML = "";
    const head = document.createElement("p");
    head.className = "warn-head";
    head.innerHTML = '<svg class="warn-tri" viewBox="0 0 24 24" width="15" height="15" aria-hidden="true">'
      + '<path d="M12 3 L22 20 H2 Z" fill="none" stroke="#c62828" stroke-width="2" stroke-linejoin="round"/>'
      + '<line x1="12" y1="9.5" x2="12" y2="14" stroke="#c62828" stroke-width="2" stroke-linecap="round"/>'
      + '<circle cx="12" cy="16.8" r="1.2" fill="#c62828"/></svg> '
      + "<strong>Im Posteingang liegen " + files.length + " Datei(en)</strong> \u2013 dort darf dauerhaft nichts liegen. Bitte auslesen oder l\u00f6schen:";
    box.appendChild(head);
    files.forEach(f => {
      const row = document.createElement("div");
      row.className = "inbox-row";
      const name = document.createElement("span");
      name.textContent = f.name + " (" + Math.max(1, Math.round(f.size / 1024)) + " KB)";
      const bView = document.createElement("button");
      bView.className = "btn secondary"; bView.textContent = "Ansehen";
      bView.addEventListener("click", () => viewInboxFile(f.name));
      const bProc = document.createElement("button");
      bProc.className = "btn secondary"; bProc.textContent = "Jetzt auslesen";
      bProc.addEventListener("click", async () => {
        bProc.disabled = true; bProc.textContent = "liest ...";
        setMsg("KI liest '" + f.name + "' ... (bitte warten, das dauert einen Moment)");
        try {
          const p = await api("/api/inbox/process", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name: f.name })
          });
          showProposal(p);
          setMsg(proposalMsg(p, "Aus dem Posteingang nachgeholt: "));
          await loadInboxWarning();
        } catch (e) {
          setMsg("Fehler bei " + f.name + ": " + e.message, true);
          bProc.disabled = false; bProc.textContent = "Jetzt auslesen";
        }
      });
      const bDel = document.createElement("button");
      bDel.className = "btn danger"; bDel.textContent = "L\u00f6schen";
      bDel.addEventListener("click", async () => {
        if (!confirm(f.name + " endg\u00fcltig l\u00f6schen?")) return;
        try {
          await api("/api/inbox/delete", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name: f.name })
          });
          await loadInboxWarning();
        } catch (e) { alert("Fehler: " + e.message); }
      });
      row.append(name, bView, bProc, bDel);
      box.appendChild(row);
    });
  }

  // ---------------------------------------------------------------- Kosten
  async function loadCosts() {
    const y = $("cost-year").value;
    const rows = await api("/api/costs" + (y ? "?year=" + y : ""));
    fill("tbl-costs", rows, [
      r => r.buchungs_id || "–", r => r.date, r => r.creditor || "–",
      r => r.rechnungsnummer || "–", r => r.category,
      r => r.property_code, r => eur(r.amount),
      r => statusBadge(r.beleg_status || "vorhanden")
    ]);
    const sum = rows.reduce((a, r) => a + (r.amount || 0), 0);
    $("costs-sum").textContent = "Summe: " + eur(sum);
  }
  $("cost-year").addEventListener("change", loadCosts);
  $("form-cost").addEventListener("submit", async e => {
    e.preventDefault();
    try {
      await api("/api/costs", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          date: $("c-date").value,
          pay_date: $("c-pay_date").value || null,
          creditor: $("c-creditor").value || null,
          rechnungsnummer: $("c-rechnungsnummer").value || null,
          description: $("c-description").value || null,
          amount: parseFloat($("c-amount").value),
          vat_rate: parseFloat($("c-vat").value || "19"),
          beleg_status: $("c-beleg_status").value,
          category: $("c-category").value,
          property_id: parseInt($("c-property").value, 10),
          unit_id: $("c-unit").value ? parseInt($("c-unit").value, 10) : null,
          note: $("c-note").value || null
        })
      });
      $("form-cost").classList.add("hidden");
      $("form-cost").reset();
      await loadCosts();
    } catch (err) { alert("Fehler: " + err.message); }
  });

  async function loadNkStatus() {
    const rows = await api("/api/nk-status");
    const rem = await api("/api/reminders");
    const years = new Set(rows.map(r => r.year));
    rem.filter(r => r.kind === "nk").forEach(r => years.add(r.year));
    if (currentYear - 1 > 2000) years.add(currentYear - 1);
    const byYear = Object.fromEntries(rows.map(r => [r.year, r]));
    const list = [...years].sort((a, b) => b - a).map(y => Object.assign({ year: y }, byYear[y] || {}));
    fill("tbl-nk-status", list, [
      r => r.year,
      r => r.zugestellt ? badge("zugestellt", "green") : badge("offen", "red"),
      r => r.zugestellt_am || "–",
      r => {
        const b = document.createElement("button");
        b.className = "btn secondary"; b.style.padding = "4px 10px";
        b.textContent = r.zugestellt ? "Häkchen entfernen" : "Als zugestellt markieren";
        b.addEventListener("click", async () => {
          try {
            await api("/api/nk-status", {
              method: "POST", headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ year: r.year, zugestellt: !r.zugestellt })
            });
            await loadNkStatus();
          } catch (e) { alert("Fehler: " + e.message); }
        });
        return b;
      }
    ]);
  }

  let expandedFlaechen = new Set();
  // Kleines Popup zur Verknuepfung Immobilie <-> Mieter; von dort Sprung in den Mieterbestand
  function statusPopup(prop) {
    const box = $("status-modal");
    $("st-code").textContent = prop.code || "";
    $("st-adresse").textContent = [prop.address, [prop.plz, prop.city].filter(Boolean).join(" ")].filter(Boolean).join(", ") || "\u2013";
    const namen = [prop.mieter_name, prop.mieter_name2].filter(Boolean).join(" + ") || "\u2013";
    $("st-mieter").textContent = namen;
    const btn = $("st-zum-mieter");
    btn.onclick = async () => {
      box.classList.add("hidden");
      const nav = document.querySelector("button[data-page=\"tenants\"]");
      if (nav) nav.click();
      await new Promise(res => setTimeout(res, 150));
      if (prop.mieter_id && typeof openTenantDetail === "function") openTenantDetail(prop.mieter_id);
    };
    box.classList.remove("hidden");
  }

  async function toggleFlaechen(prop, tr) {
    const next = tr.nextElementSibling;
    if (next && next.classList.contains("expand-row")) { next.remove(); expandedFlaechen.delete(prop.id); return; }
    expandedFlaechen.add(prop.id);
    const rooms = await api("/api/rooms?property_id=" + prop.id);
    const er = document.createElement("tr");
    er.className = "expand-row";
    const td = document.createElement("td");
    td.colSpan = 7;
    if (!rooms.length) {
      td.innerHTML = "<span class='muted'>Keine Flächen erfasst.</span>";
    } else {
      // Kopfzeile: Flur / Flurst\u00fcck der Immobilie
      const kopf = document.createElement("p");
      kopf.className = "muted small";
      kopf.style.margin = "0 0 8px";
      const flurAngaben = [prop.flur, prop.flurstueck].filter(Boolean).join("  \u00b7  ");
      kopf.textContent = flurAngaben ? "Flur / Flurst\u00fcck: " + flurAngaben : "Flur / Flurst\u00fcck: \u2013";
      const inner = document.createElement("table");
      inner.className = "inner-table";
      inner.innerHTML = "<thead><tr><th>Raum</th><th>m\u00b2</th><th>anrechenbar</th></tr></thead><tbody></tbody>";
      const tb = inner.querySelector("tbody");
      rooms.forEach(r => {
        const row = document.createElement("tr");
        const c1 = document.createElement("td"); c1.textContent = r.raum; row.appendChild(c1);
        const c2 = document.createElement("td"); c2.textContent = r.flaeche == null ? "\u2013" : num(r.flaeche, 2); row.appendChild(c2);
        const c3 = document.createElement("td");
        c3.textContent = r.flaeche == null ? "\u2013" : num(r.flaeche * (r.anrechnung ?? 1), 2);
        c3.title = "Anrechnung " + num(r.anrechnung ?? 1, 2) + (r.anrechnung === 0.25 ? " (Terrasse/Balkon)" : "");
        row.appendChild(c3);
        tb.appendChild(row);
      });
      td.prepend(kopf);
      // Fuss: Grundstuecksflaeche und darunter Wohnflaeche
      const foot = document.createElement("div");
      foot.className = "muted small";
      foot.style.margin = "8px 0 0";
      const zeile1 = document.createElement("div");
      zeile1.textContent = prop.grundstueck_flaeche != null ? "Grundst\u00fccksfl\u00e4che: " + num(prop.grundstueck_flaeche, 2) + " m\u00b2" : "Grundst\u00fccksfl\u00e4che: \u2013";
      const zeile2 = document.createElement("div");
      zeile2.textContent = prop.wohnflaeche != null ? "Wohnfl\u00e4che: " + num(prop.wohnflaeche, 2) + " m\u00b2" : "Wohnfl\u00e4che: \u2013";
      foot.append(zeile1, zeile2);
      td.append(inner, foot);
    }
    er.appendChild(td);
    tr.after(er);
  }

  // ---------------------------------------------------------------- Nebenkosten
  $("nk-year").value = currentYear - 1;
  async function calcNk() {
    const y = $("nk-year").value;
    if (!y) return;
    const data = await api("/api/nk/" + y);
    fill("tbl-nk", data.units, [
      r => r.code + " · " + r.label, r => r.property_code,
      r => num(r.area_m2), r => eur(r.prepaid),
      r => eur(r.share), r => eur(r.direct), r => eur(r.allocated),
      r => ({ text: eur(r.diff), cls: r.diff >= 0 ? "pos" : "neg" })
    ]);
    const totalPre = data.units.reduce((a, u) => a + u.prepaid, 0);
    const totalAlloc = data.units.reduce((a, u) => a + u.allocated, 0);
    $("nk-sum").textContent = "Gesamt: Vorauszahlungen " + eur(totalPre) + " · umlagefähig " + eur(totalAlloc) + " · Differenz " + eur(totalPre - totalAlloc);
  }
  $("btn-nk-calc").addEventListener("click", calcNk);

  // ---------------------------------------------------------------- Flächen
  async function loadRooms() {
    const rows = await api("/api/rooms");
    fill("tbl-rooms", rows, [
      r => r.property_code, r => r.liegenschaft || "–", r => r.flur || "–",
      r => r.flurstueck || "–", r => r.raum, r => num(r.flaeche, 2),
      r => num(r.anrechnung, 2),
      r => r.flaeche == null ? "–" : num(r.flaeche * (r.anrechnung ?? 1), 2),
      r => r.bemerkung || "–"
    ]);
    const anrech = rows.reduce((a, r) => a + (r.flaeche || 0) * (r.anrechnung ?? 1), 0);
    const total = rows.reduce((a, r) => a + (r.flaeche || 0), 0);
    $("rooms-sum").textContent = "Summe: " + num(total, 2) + " m² · anrechenbar " + num(anrech, 2) + " m²";
  }
  $("btn-show-room-form").addEventListener("click", async () => {
    $("form-room").classList.toggle("hidden");
    if ($("form-room").classList.contains("hidden")) return;
    const props = await api("/api/properties");
    const sel = $("r-property");
    sel.innerHTML = "";
    props.forEach(p => { const o = document.createElement("option"); o.value = p.id; o.textContent = p.code + " · " + p.name; sel.appendChild(o); });
  });
  $("form-room").addEventListener("submit", async e => {
    e.preventDefault();
    try {
      await api("/api/rooms", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          property_id: parseInt($("r-property").value, 10),
          raum: $("r-raum").value,
          liegenschaft: $("r-liegenschaft").value || null,
          flur: $("r-flur").value || null,
          flurstueck: $("r-flurstueck").value || null,
          flaeche: $("r-flaeche").value === "" ? null : parseFloat($("r-flaeche").value),
          anrechnung: parseFloat($("r-anrechnung").value || "1"),
          bemerkung: $("r-bemerkung").value || null
        })
      });
      $("form-room").classList.add("hidden");
      $("form-room").reset();
      await loadRooms();
    } catch (err) { alert("Fehler: " + err.message); }
  });

  // ---------------------------------------------------------------- Depot
  async function loadDepot() {
    const data = await api("/api/depot");
    fill("tbl-depot", data.entries, [
      r => r.name, r => r.isin || "–", r => num(r.anzahl, 4), r => r.buchungsdatum || "–",
      r => ({ text: eur(r.kaufwert), cls: (r.kaufwert || 0) < 0 ? "neg" : "" }),
      r => r.kurs == null ? "–" : num(r.kurs, 4),
      r => r.aktueller_wert == null ? "–" : eur(r.aktueller_wert),
      r => r.bemerkung || "–"
    ]);
    const tbody = document.querySelector("#tbl-depot tbody");
    const box = $("depot-kpis");
    box.innerHTML = "";
    [["Eingezahlt gesamt", eur(data.total_deposits), ""],
     ["Aktueller Wert", eur(data.current_value), ""]].forEach(([label, value, cls]) => {
      const card = document.createElement("div");
      card.className = "card";
      card.innerHTML = "<h3></h3><p class='" + cls + "'></p>";
      card.querySelector("h3").textContent = label;
      card.querySelector("p").textContent = value;
      box.appendChild(card);
    });
  }

  function renderDepotChart(entries) {
    const box = $("depot-chart");
    if (!box) return;
    const W = 640, H = 220, P = 36;
    const buys = entries.filter(e => (e.kaufwert || 0) > 0 && e.buchungsdatum)
        .sort((a, b) => a.buchungsdatum.localeCompare(b.buchungsdatum));
    if (!buys.length) { box.innerHTML = "<p class='muted small'>Noch keine Einzahlungen.</p>"; return; }
    let sum = 0;
    const pts = buys.map(b => { sum += b.kaufwert; return { d: b.buchungsdatum, v: sum }; });
    const minD = pts[0].d, maxD = pts[pts.length - 1].d;
    const maxV = Math.max(...pts.map(p => p.v)) * 1.1 || 1;
    const spanD = Math.max(1, (new Date(maxD) - new Date(minD)) / 86400000);
    const X = d => P + ((new Date(d) - new Date(minD)) / 86400000 / spanD) * (W - 2 * P);
    const Y = v => H - P - (v / maxV) * (H - 2 * P);
    let svg = `<svg class="chart-svg" viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg">`;
    for (let g = 0; g <= 4; g++) {
      const y = H - P - g * (H - 2 * P) / 4;
      svg += `<line x1="${P}" y1="${y}" x2="${W - P}" y2="${y}" stroke="rgba(125,211,252,0.15)"/>`;
      svg += `<text x="${P - 6}" y="${y + 4}" font-size="10" fill="#9fb0c0" text-anchor="end">${Math.round(maxV * g / 4)}</text>`;
    }
    const path = pts.map((p, i) => (i ? "L" : "M") + X(p.d).toFixed(1) + "," + Y(p.v).toFixed(1)).join(" ");
    svg += `<path d="${path}" fill="none" stroke="#7dd3fc" stroke-width="2.5" stroke-linejoin="round"/>`;
    pts.forEach(p => { svg += `<circle cx="${X(p.d).toFixed(1)}" cy="${Y(p.v).toFixed(1)}" r="3.5" fill="#7dd3fc"><title>${p.d}: ${eur(p.v)} eingezahlt</title></circle>`; });
    svg += `<text x="${W / 2}" y="${H - 8}" font-size="10" fill="#9fb0c0" text-anchor="middle">Kumulierter Kapitaleinsatz \u00fcber die Zeit</text>`;
    svg += "</svg>";
    box.innerHTML = svg;
  }

  $("form-depot").addEventListener("submit", async e => {
    e.preventDefault();
    try {
      await api("/api/depot", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: $("d-name").value,
          isin: $("d-isin").value || null,
          anzahl: $("d-anzahl").value === "" ? null : parseFloat($("d-anzahl").value),
          buchungsdatum: $("d-buchungsdatum").value || null,
          kaufwert: $("d-kaufwert").value === "" ? null : parseFloat($("d-kaufwert").value),
          kurs: $("d-kurs").value === "" ? null : parseFloat($("d-kurs").value),
          aktueller_wert: $("d-aktueller_wert").value === "" ? null : parseFloat($("d-aktueller_wert").value),
          stand_per: $("d-stand_per").value || null,
          bemerkung: $("d-bemerkung").value || null
        })
      });
      $("form-depot").classList.add("hidden");
      $("form-depot").reset();
      await loadDepot();
    } catch (err) { alert("Fehler: " + err.message); }
  });

  // ---------------------------------------------------------------- Kontakte
  async function loadContacts() {
    const kind = $("contact-kind").value;
    const rows = await api("/api/contacts" + (kind ? "?kind=" + encodeURIComponent(kind) : ""));
    fill("tbl-contacts", rows, [
      r => r.kind, r => r.name, r => r.company || "–", r => r.email || "–",
      r => r.phone || "–",
      r => [r.street, [r.zip, r.city].filter(Boolean).join(" ")].filter(Boolean).join(", ") || "–",
      r => r.notes || "–"
    ]);
    const tbody = document.querySelector("#tbl-contacts tbody");
    rows.forEach((r, i) => {
      const tr = tbody.children[i];
      if (!tr) return;
      const td = document.createElement("td");
      const del = document.createElement("button");
      del.className = "del"; del.textContent = "🗑";
      del.addEventListener("click", async () => {
        if (!confirm("Kontakt löschen?")) return;
        await api("/api/contacts/" + r.id, { method: "DELETE" });
        await loadContacts();
      });
      td.appendChild(del);
      tr.appendChild(td);
    });
  }
  $("contact-kind").addEventListener("change", loadContacts);
  $("btn-show-contact-form").addEventListener("click", () => $("form-contact").classList.toggle("hidden"));
  $("form-contact").addEventListener("submit", async e => {
    e.preventDefault();
    try {
      await api("/api/contacts", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          kind: $("ct-kind").value, name: $("ct-name").value,
          company: $("ct-company").value || null, email: $("ct-email").value || null,
          phone: $("ct-phone").value || null, street: $("ct-street").value || null,
          zip: $("ct-zip").value || null, city: $("ct-city").value || null,
          notes: $("ct-notes").value || null
        })
      });
      $("form-contact").classList.add("hidden");
      $("form-contact").reset();
      await loadContacts();
    } catch (err) { alert("Fehler: " + err.message); }
  });

  // ---------------------------------------------------------------- Dokumente
  const STATUS_DE = { draft: "Zur\u00fcckgestellt", approved: "Eingepflegt", rejected: "Verworfen" };
  const STATUS_CLS = { draft: "blue", approved: "green", rejected: "red" };

  async function loadDocuments() {
    const rows = await api("/api/documents");
    fill("tbl-documents", rows, [
      r => (r.created_at || "").slice(0, 10) || r.doc_date || "–",
      r => (r.created_at || "").slice(11, 16) || "–",
      r => r.title,
      r => r.creditor || "–",
      r => r.amount == null ? "–" : eur(r.amount),
      r => r.folder,
      r => ({ text: STATUS_DE[r.ai_status] || r.ai_status, cls: STATUS_CLS[r.ai_status] || "gray" })
    ]);
    const tbody = document.querySelector("#tbl-documents tbody");
    rows.forEach((r, i) => {
      const tr = tbody.children[i];
      if (!tr) return;
      const td = document.createElement("td");
      if (r.ai_status === "draft") {
        const b = document.createElement("button");
        b.className = "btn secondary"; b.style.padding = "4px 10px";
        b.textContent = "\u2699 Zuordnen";
        b.addEventListener("click", () => quickAssign(r));
        td.appendChild(b);
      } else if (r.ai_status === "rejected") {
        const b = document.createElement("button");
        b.className = "btn danger"; b.style.padding = "4px 10px";
        b.textContent = "\u{1F5D1} L\u00f6schen";
        b.addEventListener("click", async () => {
          if (!confirm("\u0027" + r.title + "\u0027 endg\u00fcltig l\u00f6schen? Die Datei wurde beim Verwerfen bereits entfernt.")) return;
          try { await api("/api/documents/" + r.id, { method: "DELETE" }); await loadDocuments(); }
          catch (e) { alert("Fehler: " + e.message); }
        });
        td.appendChild(b);
      } else {
        const b = document.createElement("button");
        b.className = "btn secondary"; b.style.padding = "4px 10px";
        b.textContent = "\u{1F4C2} \u00d6ffnen";
        b.addEventListener("click", async () => {
          try { await api("/api/documents/" + r.id + "/open", { method: "POST" }); }
          catch (e) { alert("Fehler: " + e.message); }
        });
        td.appendChild(b);
        if (r.parent_id == null) {
          const s = document.createElement("button");
          s.className = "btn secondary"; s.style.padding = "4px 10px"; s.style.marginLeft = "6px";
          s.textContent = "\u{1F4BE} Version";
          s.addEventListener("click", async () => {
            try {
              const res = await api("/api/documents/" + r.id + "/snapshot", { method: "POST" });
              alert("Version gesichert als: " + res.file);
            } catch (e) { alert("Fehler: " + e.message); }
          });
          td.appendChild(s);
        }
      }
      tr.appendChild(td);
    });
  }

  let quickAssignDoc = null;
  async function quickAssign(r) {
    quickAssignDoc = r;
    await fillAiPropertySelect();
    showPage("ai");
    currentDocId = r.id;
    folderSelect.value = r.folder;
    $("f-title").value = r.title || "";
    $("f-creditor").value = r.creditor || "";
    $("f-doc_date").value = r.doc_date || "";
    $("f-filename").value = "";
    $("f-steuerlich").checked = !!r.steuerlich;
    $("f-nk_relevant").checked = !!r.nk_relevant;
    $("ai-form").classList.remove("hidden");
    setMsg("Zur\u00fcckgestellten Beleg zuordnen \u2013 pr\u00fcfe Ordner, Titel, Datum und Dateinamen, dann Einpflegen.");
  }

  async function loadInsurances() {
    const rows = await api("/api/insurances");
    fill("tbl-insurances", rows, [
      r => statusBadge(r.status), r => r.company, r => r.art || "–", r => r.nummer || "–",
      r => (r.property_code || "–"), r => r.start_date || "–", r => r.end_date || "–",
      r => r.praemie == null ? "–" : eur(r.praemie), r => r.zahlungsweise || "–", r => r.notes || "–"
    ]);
  }

  async function loadProtokoll() {
    const rows = await api("/api/audit");
    fill("tbl-audit", rows, [r => r.ts, r => r.what]);
  }

  async function loadSteuer() {
    const sel = $("steuer-year");
    if (!sel.options.length) {
      for (let y = new Date().getFullYear(); y >= 2022; y--) {
        const o = document.createElement("option"); o.value = y; o.textContent = y;
        sel.appendChild(o);
      }
      sel.addEventListener("change", loadSteuer);
    }
    const rows = await api("/api/steuer?year=" + sel.value);
    fill("tbl-steuer", rows, [
      r => r.doc_date || "–", r => r.title, r => r.creditor || "–",
      r => r.amount == null ? "–" : eur(r.amount), r => r.folder,
      r => {
        const b = document.createElement("button");
        b.className = "btn secondary"; b.style.padding = "4px 10px";
        b.textContent = "\u{1F4C2} \u00d6ffnen";
        b.addEventListener("click", async () => {
          try { await api("/api/documents/" + r.id + "/open", { method: "POST" }); }
          catch (e) { alert("Fehler: " + e.message); }
        });
        return b;
      }
    ]);
    const sum = rows.reduce((a, r) => a + (r.amount || 0), 0);
    $("steuer-sum").textContent = "Summe steuerrelevante Belege " + sel.value + ": " + eur(sum);
  }

  async function loadSettings() {
    const s = await api("/api/settings");
    $("s-data_root").value = s.data_root;
    const b = $("settings-structure");
    b.classList.remove("hidden");
    if (s.structure_ok) {
      b.classList.remove("error");
      b.innerHTML = "\u2705 Die physische Ablage ist vollst\u00e4ndig \u2013 die Software arbeitet mit dieser Ordnerstruktur.";
    } else {
      b.classList.add("error");
      b.innerHTML = "\u26A0 Achtung, fehlerhaft: Es fehlen Ordner in der Ablage: " +
        s.structure_missing.join(", ") + ". Bitte im Datenordner anlegen oder Ablage-Ordner pr\u00fcfen.";
    }
  }
  $("btn-reset-db").addEventListener("click", async () => {
    if (!confirm("WIRKLICH alles auf Null setzen?\\n\\nDie komplette Datenbank wird geleert: Immobilien, Mieter, Vertr\\u00e4ge, Zahlungen, Rechnungen, Depot, Versicherungen, Kontakte, Aufgaben, Dokumente, KI-Beispiele. Die Posteingangs-Dateien werden gel\\u00f6scht. Die physischen Ablage-Ordner (00-08) bleiben unangetastet.")) return;
    const word = prompt("Zur Best\\u00e4tigung bitte genau eintippen: ALLES LOESCHEN");
    if (word !== "ALLES LOESCHEN") { alert("Best\\u00e4tigung falsch oder abgebrochen \u2013 es wurde nichts gel\u00f6scht."); return; }
    try {
      const r = await api("/api/admin/reset", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ confirm: word })
      });
      alert(r.message || "Datenbank wurde auf Null gesetzt.");
      await loadSettings();
    } catch (e) { alert("Fehler beim Zur\u00fccksetzen: " + e.message); }
  });

  $("btn-save-settings").addEventListener("click", async () => {
    try {
      await api("/api/settings", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ data_root: $("s-data_root").value })
      });
      alert("Ablage-Ordner gespeichert: " + $("s-data_root").value);
    } catch (e) { alert("Fehler: " + e.message); }
  });

  // ---------------------------------------------------------------- Landkarte (komplett lokal, offline)
  function deProj() {
    // Projektion + Normierung kommen aus den Kartendaten (Breite 1000, Norden oben)
    const PR = window.DE_KARTE.proj;
    const PHI1 = 48 * Math.PI / 180, PHI2 = 54 * Math.PI / 180, LAM0 = 10.5 * Math.PI / 180;
    const nn = Math.log(Math.cos(PHI1) / Math.cos(PHI2)) /
      Math.log(Math.tan(Math.PI / 4 + PHI2 / 2) / Math.tan(Math.PI / 4 + PHI1 / 2));
    const FF = Math.cos(PHI1) * Math.pow(Math.tan(Math.PI / 4 + PHI1 / 2), nn) / nn;
    const RHO0 = FF / Math.pow(Math.tan(Math.PI / 4 + (51 * Math.PI / 180) / 2), nn);
    return (lon, lat) => {
      const lam = lon * Math.PI / 180, phi = lat * Math.PI / 180;
      const rho = FF / Math.pow(Math.tan(Math.PI / 4 + phi / 2), nn);
      const rx = rho * Math.sin(nn * (lam - LAM0));
      const ry = RHO0 - rho * Math.cos(nn * (lam - LAM0));
      return [(rx - PR.minX) * PR.s, (PR.maxY - ry) * PR.s];
    };
  }

  const SVG_NS = "http://www.w3.org/2000/svg";
  function svgEl(tag, attrs) {
    const el = document.createElementNS(SVG_NS, tag);
    for (const k in attrs) el.setAttribute(k, attrs[k]);
    return el;
  }

  function buildKarte(props) {
    const stage = $("map-stage");
    stage.innerHTML = "";
    if (!window.DE_KARTE) { stage.textContent = "Kartendaten fehlen (karte_daten.js)."; return; }
    const P = deProj();

    const svg = svgEl("svg", {
      viewBox: `0 0 ${DE_KARTE.breite} ${DE_KARTE.hoehe}`,
      preserveAspectRatio: "xMidYMid meet", role: "img",
    });
    svg.classList.add("de-map");

    // Bundeslaender
    DE_KARTE.laender.forEach(l => {
      svg.appendChild(svgEl("path", { d: l.path, class: "de-land", "data-name": l.name }));
    });

    // Staedte
    DE_KARTE.staedte.forEach(st => {
      const [x, y] = P(st.lon, st.lat);
      svg.appendChild(svgEl("circle", { cx: x.toFixed(1), cy: y.toFixed(1), r: st.gross ? 3.4 : 2.2, class: "de-stadt" + (st.gross ? " gross" : "") }));
      const t = svgEl("text", { x: (x + 4.5).toFixed(1), y: (y + 3).toFixed(1), class: "de-stadt-name" + (st.gross ? " gross" : "") });
      t.textContent = st.name;
      svg.appendChild(t);
    });

    // Pinnadeln: nahe beieinanderliegende Objekte werden zu EINEM Punkt mit Zahl zusammengefasst
    const punkte = [];
    const nichtVerortet = [];
    props.forEach(pr => {
      const z = (pr.plz || "").trim();
      if (!z) return;
      const ko = DE_KARTE.plz[z];
      if (!ko) { nichtVerortet.push(pr); return; }
      const [x, y] = P(ko[1], ko[0]);
      const nah = punkte.find(pt => Math.hypot(pt.x - x, pt.y - y) < 14);
      if (nah) nah.props.push(pr);
      else punkte.push({ x, y, props: [pr] });
    });

    punkte.forEach(pt => {
      const g = svgEl("g", { class: "de-pin", transform: `translate(${pt.x.toFixed(1)},${pt.y.toFixed(1)})` });
      g.appendChild(svgEl("circle", { cx: 0, cy: 0, r: 7, class: "de-pin-kopf" }));
      if (pt.props.length > 1) {
        // Cluster: gleicher Kreis, Zahl drin
        const z = svgEl("text", { x: 0, y: 3.6, class: "de-pin-zahl", "text-anchor": "middle" });
        z.textContent = pt.props.length;
        g.appendChild(z);
      } else {
        g.appendChild(svgEl("circle", { cx: 0, cy: 0, r: 2.6, class: "de-pin-punkt" }));
        const lab = svgEl("text", { x: 0, y: -11, class: "de-pin-label" });
        lab.textContent = pt.props[0].code;
        g.appendChild(lab);
      }
      // Tooltip: Balken mit allen Immobilien dieses Punkts (untereinander)
      const tip = document.createElement("div");
      tip.className = "pin-tip";
      pt.props.forEach(pr => {
        const zeile = document.createElement("div");
        zeile.textContent = pr.code + " \u2013 " + [pr.address, [pr.plz, pr.city].filter(Boolean).join(" ")].filter(Boolean).join(", ");
        tip.appendChild(zeile);
      });
      const zeigen = () => {
        document.querySelectorAll(".pin-tip.open").forEach(t => t.classList.remove("open"));
        tip.classList.add("open");
        const kreis = g.querySelector("circle");
        const r = kreis.getBoundingClientRect();
        tip.style.left = (r.left + r.width / 2) + "px";
        tip.style.top = (r.top - 8) + "px";
        if (!tip.parentNode) document.body.appendChild(tip);
      };
      const verbergen = () => setTimeout(() => tip.classList.remove("open"), 300);
      g.addEventListener("mouseenter", zeigen);
      g.addEventListener("mouseleave", verbergen);
      tip.addEventListener("mouseenter", zeigen);
      tip.addEventListener("mouseleave", verbergen);
      g.addEventListener("click", ev => {
        ev.stopPropagation();
        tip.classList.contains("open") ? tip.classList.remove("open") : zeigen();
      });
      svg.appendChild(g);
    });

    stage.appendChild(svg);

    // ---- Zoom (Mausrad) + Verschieben (linke Taste halten = festhaltende Hand) ----
    // Die Ansicht darf niemals ueber den Deutschland-Ausschnitt hinausragen:
    // Am Rand wird angehalten (kein weisser Leerraum, kein endloses Weiterschieben).
    const karteEinrasten = () => {
      z.x = Math.min(Math.max(z.x, 0), Math.max(0, DE_KARTE.breite - z.w));
      z.y = Math.min(Math.max(z.y, 0), Math.max(0, DE_KARTE.hoehe - z.h));
    };
    const z = { x: -20, y: -20, w: DE_KARTE.breite + 40, h: DE_KARTE.hoehe + 40 };
    const vbSet = () => svg.setAttribute("viewBox", `${z.x} ${z.y} ${z.w} ${z.h}`);
    vbSet();
    svg.addEventListener("wheel", e => {
      e.preventDefault();
      const maxW = DE_KARTE.breite + 40, minW = maxW / 12;
      let nw = Math.min(maxW, Math.max(minW, z.w * (e.deltaY > 0 ? 1.15 : 1 / 1.15)));
      const sk = nw / z.w;
      const r = svg.getBoundingClientRect();
      const mx = z.x + (e.clientX - r.left) / r.width * z.w;
      const my = z.y + (e.clientY - r.top) / r.height * z.h;
      z.x = mx - (mx - z.x) * sk;
      z.y = my - (my - z.y) * sk;
      z.w = nw; z.h = z.h * sk;
      karteEinrasten();
      vbSet();
    }, { passive: false });

    let ziehe = null;
    svg.style.cursor = "grab";
    svg.addEventListener("pointerdown", e => {
      if (e.button !== 0) return;
      ziehe = { x: e.clientX, y: e.clientY };
      svg.setPointerCapture(e.pointerId);
      svg.style.cursor = "grabbing";
    });
    svg.addEventListener("pointermove", e => {
      if (!ziehe) return;
      const r = svg.getBoundingClientRect();
      z.x -= (e.clientX - ziehe.x) / r.width * z.w;
      z.y -= (e.clientY - ziehe.y) / r.height * z.h;
      karteEinrasten();
      ziehe = { x: e.clientX, y: e.clientY };
      vbSet();
    });
    const ziehEnde = () => { ziehe = null; svg.style.cursor = "grab"; };
    svg.addEventListener("pointerup", ziehEnde);
    svg.addEventListener("pointercancel", ziehEnde);

    if (nichtVerortet.length) {
      const hin = document.createElement("p");
      hin.className = "hint";
      hin.style.margin = "10px 4px 0";
      hin.textContent = "Nicht verortet (PLZ unbekannt): " + nichtVerortet.map(pr => pr.code).join(", ");
      stage.appendChild(hin);
    }
    if (!props.length) {
      const hin = document.createElement("p");
      hin.className = "hint";
      hin.style.margin = "10px 4px 0";
      hin.textContent = "Noch keine Immobilien angelegt.";
      stage.appendChild(hin);
    }
  }

  // Maus-Zurueck-Taste (die hintere Maustaste) schliesst die Landkarte
  $("map-overlay").addEventListener("mousedown", e => {
    if (e.button === 3) { $("map-overlay").classList.add("hidden"); }
  });

  $("btn-karte").addEventListener("click", () => {
    buildKarte(cachedProperties);
    $("map-overlay").classList.remove("hidden");
  });
  $("map-zurueck").addEventListener("click", () => $("map-overlay").classList.add("hidden"));

  $("st-close").addEventListener("click", () => $("status-modal").classList.add("hidden"));
  // Status-Kasten sofort zeigen (unten rechts unter der Tabelle)
  refreshPropAiStatus();
  showPage("start");
});
