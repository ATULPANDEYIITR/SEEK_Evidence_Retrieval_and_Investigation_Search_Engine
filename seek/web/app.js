const $ = (selector) => document.querySelector(selector);
const state = { activeCaseId: null, toastTimer: null };

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...(options.headers || {}) },
  });
  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json") ? await response.json() : await response.blob();
  if (!response.ok) throw new Error(payload.error || \`Request failed (\${response.status})\`);
  return payload;
}

function toast(message) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.add("visible");
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => element.classList.remove("visible"), 3200);
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function addMeta(parent, values) {
  const meta = element("div", "item-meta");
  values.filter(Boolean).forEach((value) => meta.append(element("span", "", value)));
  parent.append(meta);
}

async function refresh() {
  const [summary, evidence, cases] = await Promise.all([
    api("/api/v1/summary"), api("/api/v1/evidence?limit=8"), api("/api/v1/investigations?limit=10"),
  ]);
  $("#metric-evidence").textContent = summary.evidence_count;
  $("#metric-cases").textContent = summary.investigation_count;
  $("#metric-open").textContent = summary.open_investigations;
  $("#metric-audit").textContent = summary.audit_event_count;
  $("#connection-label").textContent = \`Local service online · \${summary.search_engine}\`;
  renderEvidence(evidence.items, "#recent-evidence", "No evidence records yet. Add a record to begin.");
  renderCases(cases.items);
}

function renderEvidence(items, target, emptyMessage) {
  const container = $(target);
  container.replaceChildren();
  if (!items.length) {
    container.append(element("div", "empty-state", emptyMessage));
    return;
  }
  for (const item of items) {
    const card = element("article", "result-item");
    card.append(element("strong", "", \`\${item.title} · #\${item.id}\`));
    if (item.snippet) card.append(element("p", "", item.snippet));
    addMeta(card, [item.source_name, item.created_at, \`SHA-256 \${item.sha256.slice(0, 12)}…\`]);
    container.append(card);
  }
}

function renderCases(items) {
  const container = $("#case-list");
  container.replaceChildren();
  if (!items.length) {
    container.append(element("div", "empty-state", "No investigations have been created."));
    return;
  }
  for (const item of items) {
    const card = element("article", "case-item");
    const info = element("div");
    info.append(element("strong", "", item.title));
    addMeta(info, [item.case_key, \`\${item.evidence_count} linked evidence\`, item.updated_at]);
    const open = element("button", "case-open", "Open");
    open.type = "button";
    open.addEventListener("click", () => openCase(item.id));
    card.append(info, open);
    container.append(card);
  }
}

async function searchEvidence(query) {
  const result = await api(\`/api/v1/search?q=\${encodeURIComponent(query)}&limit=30\`);
  $("#search-meta").textContent = \`\${result.total} match(es) · \${result.engine} · query: \${result.query}\`;
  renderEvidence(result.items, "#search-results", "No matching evidence was found.");
}

async function openCase(caseId) {
  const item = await api(\`/api/v1/investigations/\${caseId}\`);
  state.activeCaseId = caseId;
  $("#case-detail").classList.remove("hidden");
  $("#detail-title").textContent = item.title;
  $("#detail-key").textContent = \`\${item.case_key} · \${item.status}\`;
  $("#detail-description").textContent = item.description || "No description supplied.";
  const evidence = $("#detail-evidence");
  evidence.replaceChildren();
  if (!item.evidence.length) evidence.append(element("div", "empty-state", "No evidence linked to this investigation."));
  item.evidence.forEach((record) => {
    const card = element("div", "result-item");
    card.append(element("strong", "", \`\${record.title} · #\${record.id}\`));
    addMeta(card, [record.source_name, record.sha256.slice(0, 16)]);
    evidence.append(card);
  });
  const notes = $("#detail-notes");
  notes.replaceChildren();
  if (!item.notes.length) notes.append(element("div", "empty-state", "No notes have been added."));
  item.notes.forEach((record) => {
    const card = element("article", "note-item");
    card.append(element("p", "", record.body));
    addMeta(card, [record.author, record.created_at, \`SHA-256 \${record.sha256.slice(0, 12)}…\`]);
    notes.append(card);
  });
  $("#case-detail").scrollIntoView({ behavior: "smooth", block: "start" });
}

$("#evidence-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  try {
    const result = await api("/api/v1/evidence", { method: "POST", body: JSON.stringify({
      title: form.get("title"), source_name: form.get("source_name") || "manual-entry",
      tags: String(form.get("tags") || "").split(",").map((tag) => tag.trim()).filter(Boolean),
      content: form.get("content"),
    }) });
    toast(result.created ? "Evidence stored and indexed." : "Duplicate content detected. Existing evidence retained.");
    event.currentTarget.reset();
    await refresh();
  } catch (error) { toast(error.message); }
});

$("#search-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try { await searchEvidence($("#search-query").value); }
  catch (error) { toast(error.message); }
});

$("#case-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  try {
    const item = await api("/api/v1/investigations", { method: "POST", body: JSON.stringify({
      title: form.get("title"), description: form.get("description"),
    }) });
    toast(\`Investigation \${item.case_key} created.\`);
    event.currentTarget.reset();
    await refresh();
    await openCase(item.id);
  } catch (error) { toast(error.message); }
});

$("#link-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.activeCaseId) return;
  const form = new FormData(event.currentTarget);
  try {
    await api(\`/api/v1/investigations/\${state.activeCaseId}/evidence\`, { method: "POST", body: JSON.stringify({ evidence_id: Number(form.get("evidence_id")) }) });
    toast("Evidence linked to investigation.");
    event.currentTarget.reset();
    await openCase(state.activeCaseId);
    await refresh();
  } catch (error) { toast(error.message); }
});

$("#note-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.activeCaseId) return;
  const form = new FormData(event.currentTarget);
  try {
    await api(\`/api/v1/investigations/\${state.activeCaseId}/notes\`, { method: "POST", body: JSON.stringify({ body: form.get("body") }) });
    toast("Investigation note appended.");
    event.currentTarget.reset();
    await openCase(state.activeCaseId);
    await refresh();
  } catch (error) { toast(error.message); }
});

$("#close-detail").addEventListener("click", () => {
  $("#case-detail").classList.add("hidden");
  state.activeCaseId = null;
});

$("#export-case").addEventListener("click", async () => {
  if (!state.activeCaseId) return;
  try {
    const blob = await api(\`/api/v1/investigations/\${state.activeCaseId}/export\`);
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = \`seek-investigation-\${state.activeCaseId}.zip\`;
    document.body.append(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  } catch (error) { toast(error.message); }
});

$("#verify-button").addEventListener("click", async () => {
  const output = $("#integrity-result");
  output.textContent = "Verifying evidence and audit history…";
  output.className = "integrity-result";
  try {
    const result = await api("/api/v1/verify");
    output.classList.add(result.valid ? "valid" : "invalid");
    output.textContent = result.valid
      ? \`Integrity valid · \${result.evidence_checked} evidence record(s), \${result.notes_checked} note(s), \${result.audit_events_checked} audit event(s) checked.\`
      : \`Integrity verification failed: \${result.failures.join("; ")}\`;
  } catch (error) {
    output.classList.add("invalid");
    output.textContent = error.message;
  }
});

$("#refresh-button").addEventListener("click", () => refresh().catch((error) => toast(error.message)));

refresh().catch((error) => {
  $("#connection-label").textContent = "Local service unavailable";
  toast(error.message);
});
