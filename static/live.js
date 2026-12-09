/* EventMind live UI: agent progress, OSM venue map and calendar exports. */
(() => {
  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => [...root.querySelectorAll(s)];
  const stateLive = { map: null, layer: null, markers: [], timer: null, started: 0, venuesSeq: 0 };

  const pad = n => String(n).padStart(2, "0");
  const datePlus = (iso, days) => {
    const d = new Date(iso + "T12:00:00");
    d.setDate(d.getDate() + days);
    return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
  };
  const escapeICS = value => String(value || "").replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\r?\n/g, "\\n");
  const compactDate = value => String(value).replace(/-/g, "");
  function parseTimes(value) {
    if (!value || /all\s*day/i.test(value)) return null;
    const matches = [...String(value).matchAll(/(\d{1,2})(?::(\d{2}))?\s*([ap])?\.?m?\.?/gi)];
    const times = matches.filter(m => m[2] || m[3]).map(m => {
      let h = Number(m[1]), minute = Number(m[2] || 0);
      if ((m[3] || "").toLowerCase() === "p" && h < 12) h += 12;
      if ((m[3] || "").toLowerCase() === "a" && h === 12) h = 0;
      return h <= 23 && minute <= 59 ? [h, minute] : null;
    }).filter(Boolean);
    return times.length ? times : null;
  }
  function planEvents(plan, eventDate) {
    const out = [];
    (plan?.schedule?.items || []).forEach(item => {
      const date = item.date || eventDate;
      if (!date) return;
      const times = parseTimes(item.time);
      let start = date, end = datePlus(date, 1), allDay = !times;
      if (times) {
        start = date + "T" + pad(times[0][0]) + ":" + pad(times[0][1]) + ":00";
        const finish = times[1] || [Math.min(23, times[0][0] + 1), times[0][1]];
        end = date + "T" + pad(finish[0]) + ":" + pad(finish[1]) + ":00";
        if (end <= start) end = datePlus(date, 1) + "T00:00:00";
      }
      out.push({ title: item.title, details: [item.details, item.owner && "Owner: " + item.owner].filter(Boolean).join("\n"), start, end, allDay });
    });
    (plan?.checklist?.items || []).forEach(item => {
      if (item.due) out.push({
        title: "☐ " + item.task,
        details: [item.category, item.priority && "Priority: " + item.priority, item.details].filter(Boolean).join(" · "),
        start: item.due, end: datePlus(item.due, 1), allDay: true
      });
    });
    return out;
  }
  const icsDate = (value, allDay) => allDay ? compactDate(value.slice(0, 10)) : compactDate(value.slice(0, 10)) + "T" + value.slice(11, 13) + value.slice(14, 16) + "00";
  function buildICS(events, title) {
    const now = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
    const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//EventMind//Event Plan//EN", "CALSCALE:GREGORIAN", "X-WR-CALNAME:" + escapeICS(title)];
    events.forEach((event, index) => {
      lines.push("BEGIN:VEVENT", "UID:eventmind-" + index + "-" + Date.now() + "@eventmind", "DTSTAMP:" + now,
        (event.allDay ? "DTSTART;VALUE=DATE:" : "DTSTART:") + icsDate(event.start, event.allDay),
        (event.allDay ? "DTEND;VALUE=DATE:" : "DTEND:") + icsDate(event.end, event.allDay),
        "SUMMARY:" + escapeICS(event.title), "DESCRIPTION:" + escapeICS(event.details), "END:VEVENT");
    });
    lines.push("END:VCALENDAR");
    return lines.join("\r\n");
  }
  function downloadCalendar() {
    const input = state.input || {};
    const events = planEvents({ schedule: state.results.schedule, checklist: state.results.checklist }, input.date);
    const blob = new Blob([buildICS(events, (input.event_type || "Event") + " plan")], { type: "text/calendar;charset=utf-8" });
    const url = URL.createObjectURL(blob), a = document.createElement("a");
    a.href = url; a.download = "eventmind-plan.ics"; a.click(); URL.revokeObjectURL(url);
  }
  function googleCalendarLinks() {
    const input = state.input || {};
    const events = planEvents({ schedule: state.results.schedule }, input.date);
    const panel = $("#gcalList");
    panel.replaceChildren();
    const note = document.createElement("p");
    note.textContent = "Choose an item to open it in Google Calendar. Download the .ics file to import the whole plan.";
    panel.append(note);
    events.forEach(event => {
      const link = document.createElement("a");
      const dates = icsDate(event.start, event.allDay) + "/" + icsDate(event.end, event.allDay);
      link.href = "https://calendar.google.com/calendar/render?action=TEMPLATE&text=" +
        encodeURIComponent(event.title) + "&dates=" + dates + "&details=" + encodeURIComponent(event.details || "");
      link.target = "_blank"; link.rel = "noopener noreferrer";
      link.textContent = event.start.slice(0, 10) + " · " + event.title;
      panel.append(link);
    });
    panel.hidden = false;
  }
  function parseCalendar(text) {
    const lines = text.replace(/\r?\n[ \t]/g, "").split(/\r?\n/), events = [];
    let current = null;
    lines.forEach(line => {
      if (line === "BEGIN:VEVENT") current = {};
      else if (line === "END:VEVENT") { if (current?.start) events.push(current); current = null; }
      else if (current) {
        const index = line.indexOf(":"); if (index < 0) return;
        const key = line.slice(0, index).split(";")[0].toUpperCase(), value = line.slice(index + 1);
        if (key === "SUMMARY") current.title = value.replace(/\\,/g, ",");
        if (key === "DTSTART" && /^\d{8}/.test(value)) {
          current.start = value.slice(0, 8);
          current.time = value.length >= 13 ? value.slice(9, 11) + ":" + value.slice(11, 13) : "all day";
          current.allDay = line.includes("VALUE=DATE");
        }
        if (key === "DTEND" && /^\d{8}/.test(value)) current.end = value.slice(0, 8);
      }
    });
    return events;
  }
  function checkClashes(file) {
    const out = $("#clashOut"), reader = new FileReader();
    reader.onload = () => {
      try {
        const busy = parseCalendar(String(reader.result)), input = state.input || {};
        const dates = new Map();
        busy.forEach(item => {
          const day = item.start.slice(0, 4) + "-" + item.start.slice(4, 6) + "-" + item.start.slice(6, 8);
          (dates.get(day) || dates.set(day, []).get(day)).push(item);
        });
        const planned = planEvents({ schedule: state.results.schedule }, input.date);
        const clashes = planned.flatMap(item => {
          const day = item.start.slice(0, 10);
          return (dates.get(day) || []).map(existing => ({ day, planned: item.title, existing: existing.title || "Busy" }));
        });
        out.replaceChildren();
        const heading = document.createElement("b");
        heading.textContent = clashes.length ? clashes.length + " possible calendar clash(es)" : "No clashes found";
        out.append(heading);
        clashes.slice(0, 15).forEach(item => {
          const p = document.createElement("p");
          p.textContent = item.day + " · " + item.planned + " overlaps " + item.existing;
          out.append(p);
        });
        if (!clashes.length) {
          const p = document.createElement("p"); p.textContent = "Checked " + busy.length + " calendar entries. Repeating events are not expanded."; out.append(p);
        }
        out.hidden = false;
      } catch {
        out.textContent = "Could not read that calendar file. Please export it as .ics and try again.";
        out.hidden = false;
      }
    };
    reader.readAsText(file);
  }
  function injectCalendarTools() {
    if ($("#calTools")) return;
    const section = document.createElement("section");
    section.id = "calTools"; section.className = "cal-tools"; section.hidden = true;
    section.innerHTML = '<div class="cal-head"><p class="section-kicker">PUT IT ON YOUR CALENDAR</p><h3>Take the plan with you</h3></div>' +
      '<div class="cal-actions"><button class="button button-primary" id="icsBtn" type="button">↓ Download .ics (all items)</button>' +
      '<button class="button button-outline" id="gcalBtn" type="button">Add to Google Calendar</button>' +
      '<label class="button button-outline cal-file">Check my calendar for clashes<input id="busyFile" type="file" accept=".ics,text/calendar" hidden></label></div>' +
      '<p class="cal-note">No sign-in needed. Calendar checking reads an .ics file you select; it stays in your browser.</p>' +
      '<div id="gcalList" class="gcal-list" hidden></div><div id="clashOut" class="clash-out" hidden></div>';
    $("#planMeta").after(section);
    $("#icsBtn").addEventListener("click", downloadCalendar);
    $("#gcalBtn").addEventListener("click", () => $("#gcalList").hidden ? googleCalendarLinks() : ($("#gcalList").hidden = true));
    $("#busyFile").addEventListener("change", event => { if (event.target.files[0]) checkClashes(event.target.files[0]); event.target.value = ""; });
  }

  function injectProgressUI() {
    $$(".agent-card").forEach(card => {
      if (card.dataset.agent === "mastermind" || $(".chips", card)) return;
      const chips = document.createElement("div"); chips.className = "chips";
      ["schedule", "budget", "checklist"].forEach(key => {
        const chip = document.createElement("span"); chip.className = "chip"; chip.dataset.d = key; chip.dataset.s = "wait";
        chip.textContent = key[0].toUpperCase() + key.slice(1); chips.append(chip);
      });
      $(".agent-description", card).after(chips);
    });
    if (!$("#liveBar")) {
      const bar = document.createElement("div"); bar.id = "liveBar"; bar.className = "live-bar"; bar.hidden = true;
      bar.innerHTML = '<div class="live-track"><div class="live-fill" id="liveFill"></div></div><div class="live-meta"><span id="liveStep">Starting…</span><span id="liveClock">0:00</span></div>';
      $(".agents-section .section-heading").after(bar);
    }
    if (!$("#skeleton")) {
      const skeleton = document.createElement("div"); skeleton.id = "skeleton"; skeleton.className = "skeleton"; skeleton.hidden = true;
      skeleton.innerHTML = '<div class="sk-title"></div><div class="sk-card"><b>Preparing your plan…</b><i></i><i></i><i class="short"></i></div>';
      $(".workflow-footnote").after(skeleton);
    }
    injectCalendarTools();
  }
  function setProgress(label, percent) {
    if (label) $("#liveStep").textContent = label;
    $("#liveFill").style.width = Math.min(100, percent) + "%";
  }
  function startProgress() {
    stateLive.started = Date.now(); $("#liveBar").hidden = false; $("#skeleton").hidden = false;
    $("#calTools").hidden = true; setProgress("Mastermind is reading the brief", 4);
    clearInterval(stateLive.timer);
    stateLive.timer = setInterval(() => {
      const seconds = Math.floor((Date.now() - stateLive.started) / 1000);
      $("#liveClock").textContent = Math.floor(seconds / 60) + ":" + pad(seconds % 60);
    }, 1000);
    $$(".chip").forEach(chip => chip.dataset.s = "wait");
  }
  function progress(event) {
    if (event.agent === "scout") {
      setProgress(event.state === "start" ? "Finding real venues near " + String(event.location || "") : "Venue scouting complete", 12);
      return;
    }
    if (event.agent === "mastermind") { setProgress("Mastermind mapped the work", 18); return; }
    const card = $("#agent-" + event.agent);
    const chip = card && $('.chip[data-d="' + event.deliverable + '"]', card);
    if (chip) chip.dataset.s = event.state === "start" ? "run" : (event.approved === false ? "bad" : "done");
    const percent = event.agent === "workhorse" ? 28 : 68;
    setProgress((event.agent === "workhorse" ? "Drafting " : "Reviewing ") + (event.deliverable || "deliverables"), percent);
  }
  function finishProgress() {
    clearInterval(stateLive.timer); $("#skeleton").hidden = true;
    $("#liveFill").style.width = "100%"; $("#liveStep").textContent = "Plan complete";
    $("#calTools").hidden = false;
    $$(".chip").forEach(chip => { if (chip.dataset.s === "run") chip.dataset.s = "done"; });
  }
  function loadLeaflet() {
    if (window.L) return Promise.resolve(window.L);
    if (stateLive.leafletPromise) return stateLive.leafletPromise;
    stateLive.leafletPromise = new Promise((resolve, reject) => {
      if (!$("#leafletCss")) {
        const css = document.createElement("link"); css.id = "leafletCss"; css.rel = "stylesheet";
        css.href = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.css"; document.head.append(css);
      }
      const script = document.createElement("script");
      script.src = "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.js";
      script.onload = () => resolve(window.L); script.onerror = reject; document.head.append(script);
    }).catch(error => { stateLive.leafletPromise = null; throw error; });
    return stateLive.leafletPromise;
  }
  function ensureVenuePanel() {
    let panel = $("#venuePanel"); if (panel) return panel;
    panel = document.createElement("section"); panel.id = "venuePanel"; panel.className = "venue-panel"; panel.hidden = true;
    panel.innerHTML = '<div class="venue-head"><b id="venueTitle">Nearby venues</b><span id="venueSub"></span></div><p id="venueMsg" class="venue-msg" hidden></p><div id="venueMap" class="venue-map"></div><div id="venueList" class="venue-list"></div><p class="venue-credit">Map data © OpenStreetMap contributors. Confirm availability and pricing directly with each venue.</p>';
    const location = $("#location"), host = location?.closest(".field") || location?.parentElement;
    if (host) host.after(panel);
    return panel;
  }
  async function displayVenues(data, planning = false) {
    const seq = ++stateLive.venuesSeq;
    const panel = ensureVenuePanel(); panel.hidden = false;
    const venues = data?.venues || [], message = $("#venueMsg"), list = $("#venueList"), map = $("#venueMap");
    $("#venueTitle").textContent = data?.ok ? (planning ? "Venues the agents can consider" : "Venues near " + (data.center?.label || data.query)) : "Location preview";
    $("#venueSub").textContent = venues.length ? venues.length + " places found · " + Math.round(data.radius_m / 1000) + " km radius" : "";
    message.hidden = !data?.message; message.textContent = data?.message || "";
    list.replaceChildren(); map.hidden = !data?.ok;
    if (!data?.ok) return;
    venues.forEach((venue, index) => {
      const card = document.createElement("div"); card.className = "vcard"; card.tabIndex = 0; card.setAttribute("role", "button"); card.setAttribute("aria-label", "Show " + venue.name + " on the map"); card.dataset.index = index;
      const name = document.createElement("b"); name.textContent = venue.name;
      const detail = document.createElement("small"); detail.textContent = venue.kind + " · " + venue.distance_km + " km away" + (venue.address ? " · " + venue.address : "");
      const links = document.createElement("div"); links.className = "vlinks";
      const mapsLink = document.createElement("a"); mapsLink.href = "https://www.google.com/maps/search/?api=1&query=" + venue.lat + "," + venue.lon;
      mapsLink.target = "_blank"; mapsLink.rel = "noopener"; mapsLink.textContent = "Open in Maps"; links.append(mapsLink);
      if (venue.website) {
        try {
          const websiteUrl = new URL(venue.website, window.location.origin);
          if (websiteUrl.protocol === "https:" || websiteUrl.protocol === "http:") {
            const website = document.createElement("a"); website.href = websiteUrl.href;
            website.target = "_blank"; website.rel = "noopener noreferrer"; website.textContent = "Website"; links.append(website);
          }
        } catch { /* Ignore malformed venue website values. */ }
      }
      card.append(name, detail, links); list.append(card);
    });
    try {
      const L = await loadLeaflet(); if (seq !== stateLive.venuesSeq) return;
      if (!stateLive.map) {
        stateLive.map = L.map(map, { scrollWheelZoom: false }).setView([data.center.lat, data.center.lon], 14);
        L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' }).addTo(stateLive.map);
        stateLive.layer = L.layerGroup().addTo(stateLive.map);
      }
      stateLive.layer.clearLayers(); stateLive.markers = [];
      const center = L.marker([data.center.lat, data.center.lon]).addTo(stateLive.layer).bindPopup("Your requested location");
      const points = [[data.center.lat, data.center.lon]];
      venues.forEach(venue => {
        const popup = document.createElement("div"); popup.textContent = venue.name + " · " + venue.distance_km + " km";\n        const marker = L.marker([venue.lat, venue.lon]).addTo(stateLive.layer).bindPopup(popup);
        stateLive.markers.push(marker); points.push([venue.lat, venue.lon]);
      });
      const focusVenue = card => {
        const marker = stateLive.markers[Number(card.dataset.index)];
        if (marker) { stateLive.map.flyTo(marker.getLatLng(), 16); marker.openPopup(); }
      };
      list.onclick = event => {
        const card = event.target.closest(".vcard"); if (card) focusVenue(card);
      };
      list.onkeydown = event => {
        if (event.key !== "Enter" && event.key !== " ") return;
        const card = event.target.closest(".vcard"); if (!card) return;
        event.preventDefault(); focusVenue(card);
      };
      setTimeout(() => { stateLive.map.invalidateSize(); if (points.length > 1) stateLive.map.fitBounds(points, { padding: [24, 24], maxZoom: 16 }); else center.openPopup(); }, 100);
    } catch {
      map.hidden = true; message.hidden = false;
      message.textContent = (message.textContent + " The interactive map could not load, but the venue list is available.").trim();
    }
  }
  function initVenueSearch() {
    const input = $("#location"); if (!input) return;
    const lookup = async () => {
      const query = input.value.trim();
      if (query.length < 2 || $("#format")?.value === "virtual") {
        stateLive.venuesSeq++;
        if ($("#venuePanel")) $("#venuePanel").hidden = true;
        return;
      }
      const panel = ensureVenuePanel(); panel.hidden = false; $("#venueTitle").textContent = "Searching nearby venues…";
      try {
        const eventType = $('[name="event_type"]')?.value || "";
        const response = await fetch("/api/venues?q=" + encodeURIComponent(query) + "&event_type=" + encodeURIComponent(eventType));
        if (!response.ok) throw new Error(response.status === 429 ? "Too many map requests. Please wait a few minutes." : "Venue lookup failed.");
        const data = await response.json();
        if (input.value.trim() === query) displayVenues(data);
      } catch (error) {
        $("#venueMsg").hidden = false; $("#venueMsg").textContent = error.message || "Map lookup failed. You can still plan your event.";
      }
    };
    let timer;
    ["change", "blur"].forEach(name => input.addEventListener(name, () => { clearTimeout(timer); timer = setTimeout(lookup, 400); }));
    $("#format")?.addEventListener("change", lookup);
  }
  function boot() {
    injectProgressUI(); initVenueSearch();
    const originalHandle = window.handle;
    if (typeof originalHandle === "function") {
      window.handle = function (event) {
        if (event?.type === "progress") { progress(event); return; }
        if (event?.type === "venues") { displayVenues(event, true); }
        const result = originalHandle.apply(this, arguments);
        if (event?.type === "final") finishProgress();
        if (event?.type === "error") { clearInterval(stateLive.timer); $("#skeleton").hidden = true; $("#liveStep").textContent = "Run stopped"; }
        return result;
      };
    }
    const originalStart = window.start;
    if (typeof originalStart === "function") {
      window.start = function () {
        startProgress();
        return originalStart.apply(this, arguments);
      };
      $("#eventForm")?.addEventListener("submit", () => startProgress());
    }
    const originalReset = window.reset;
    if (typeof originalReset === "function") {
      window.reset = function () { clearInterval(stateLive.timer); return originalReset.apply(this, arguments); };
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
