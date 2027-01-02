/* Wiretap console front end: no framework, no build step. */
(() => {
  "use strict";

  const boot = JSON.parse(document.getElementById("boot").textContent || "{}");
  const $ = (id) => document.getElementById(id);
  const PROXY_URL = boot.proxy_url || "http://127.0.0.1:8080";
  const RESPONSE_TIMEOUT_MS = Math.max(1, Number(boot.response_timeout) || 30) * 1000;
  const POLL_MS = 650;

  const state = {
    flows: [],
    pending: 0,
    total: 0,
    serverOffset: 0,
    selectedId: null,
    detail: null,
    editing: false,
    editFlowId: null,
    showOriginal: false,
    tab: "request",
    filter: "",
    busy: false,
    knownPending: new Set(),
    firstFlows: true,
    railSig: "",
    listInFlight: false,
    detailInFlight: false,
    deadline: 0,
    timeoutNoted: false,
  };

  // ------------------------------------------------------------------ utils

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function fmtBytes(n) {
    if (n < 1024) return n + " bytes";
    if (n < 1024 * 1024) return (n / 1024).toFixed(n < 10240 ? 1 : 0) + " KB";
    return (n / (1024 * 1024)).toFixed(1) + " MB";
  }

  function fmtClock(epochSeconds) {
    const d = new Date(epochSeconds * 1000);
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }

  function nowServer() {
    return Date.now() + state.serverOffset;
  }

  function shortPath(url) {
    try {
      const u = new URL(url);
      return (u.pathname || "/") + (u.search || "");
    } catch (_err) {
      return url;
    }
  }

  function isPendingFlow(flow) {
    return flow.state === "intercepted" || flow.state === "modified";
  }

  function tagFor(flow) {
    if (flow.state === "modified") return { text: "edited", tone: "live" };
    if (flow.state === "intercepted") return { text: "waiting", tone: "live" };
    if (flow.state === "sending") return { text: "sending", tone: "live" };
    if (flow.state === "dropped") return { text: "dropped", tone: "" };
    if (flow.state === "error") return { text: "error", tone: "bad" };
    if (flow.state === "responded" && flow.status_code != null) {
      return { text: String(flow.status_code), tone: flow.status_code >= 400 ? "bad" : "" };
    }
    return { text: flow.state, tone: "" };
  }

  function toast(message, kind) {
    const box = $("toasts");
    const node = el("div", "toast" + (kind ? " is-" + kind : ""), message);
    box.appendChild(node);
    while (box.children.length > 4) box.firstElementChild.remove();
    const life = 3600 + Math.min(2400, message.length * 12);
    setTimeout(() => {
      node.classList.add("is-leaving");
      setTimeout(() => node.remove(), 220);
    }, life);
    return node;
  }

  async function api(path, options = {}) {
    const init = { cache: "no-store", ...options };
    if (init.body !== undefined && typeof init.body !== "string") {
      init.body = JSON.stringify(init.body);
      init.headers = { "Content-Type": "application/json", ...(init.headers || {}) };
    }
    let response;
    try {
      response = await fetch(path, init);
    } catch (_err) {
      const error = new Error("The console server is not reachable.");
      error.status = 0;
      throw error;
    }
    let data = null;
    try {
      data = await response.json();
    } catch (_err) {
      data = null;
    }
    if (!response.ok) {
      const error = new Error((data && data.error) || "Request failed (" + response.status + ").");
      error.status = response.status;
      error.data = data || {};
      throw error;
    }
    return data || {};
  }

  // ------------------------------------------------------------------- rail

  function visibleFlows() {
    const needle = state.filter.trim().toLowerCase();
    const matches = (flow) => {
      if (!needle) return true;
      return (flow.method + " " + flow.url).toLowerCase().includes(needle);
    };
    const pending = state.flows.filter((f) => f.pending && matches(f)).sort((a, b) => a.sequence - b.sequence);
    const history = state.flows.filter((f) => !f.pending && matches(f)).sort((a, b) => b.sequence - a.sequence);
    return { pending, history };
  }

  function railSignature(groups) {
    const part = (list) =>
      list.map((f) => [f.id, f.state, f.modified, f.method, f.url, f.status_code, f.error].join("~")).join(";");
    return (
      part(groups.pending) + "|" + part(groups.history) + "|" + state.selectedId + "|" +
      (state.detail ? state.detail.state + state.detail.modified : "")
    );
  }

  function flowRow(flow) {
    const tag = tagFor(flow);
    const row = el("button", "flow" + (flow.pending ? " is-pending" : ""));
    row.type = "button";
    row.setAttribute("role", "option");
    row.setAttribute("aria-selected", flow.id === state.selectedId ? "true" : "false");
    row.dataset.id = flow.id;
    row.title = flow.method + " " + flow.url;

    row.appendChild(el("span", "flow-seq", "#" + flow.sequence));
    row.appendChild(el("span", "flow-method", flow.method));

    const path = el("span", "flow-path", shortPath(flow.url));
    row.appendChild(path);

    const tagNode = el("span", "flow-tag" + (tag.tone ? " is-" + tag.tone : ""), tag.text);
    row.appendChild(tagNode);

    row.addEventListener("click", () => {
      selectFlow(flow.id);
    });
    return row;
  }

  function renderRail(force) {
    const groups = visibleFlows();
    const sig = railSignature(groups);
    if (!force && sig === state.railSig) return;
    state.railSig = sig;

    const list = $("flow-list");
    list.textContent = "";

    if (groups.pending.length) {
      const title = el("div", "group-title is-waiting");
      title.appendChild(el("span", "", "Waiting"));
      title.appendChild(el("span", "count", String(groups.pending.length)));
      list.appendChild(title);
      for (const flow of groups.pending) list.appendChild(flowRow(flow));
    }
    if (groups.history.length) {
      const title = el("div", "group-title");
      title.appendChild(el("span", "", "History"));
      title.appendChild(el("span", "count", String(groups.history.length)));
      list.appendChild(title);
      for (const flow of groups.history) list.appendChild(flowRow(flow));
    }

    const empty = state.flows.length === 0;
    $("rail-empty").hidden = !empty;
    if (!empty && groups.pending.length === 0 && groups.history.length === 0) {
      $("rail-empty").hidden = false;
      $("rail-empty").textContent = "No captured flow matches “" + state.filter.trim() + "”.";
    } else if (empty) {
      $("rail-empty").textContent =
        "Nothing captured yet. Requests will show up here the moment they hit the proxy.";
    }
    list.hidden = groups.pending.length === 0 && groups.history.length === 0;
  }

  // -------------------------------------------------------------- selection

  function defaultTab(flow) {
    return isPendingFlow(flow) ? "request" : "response";
  }

  async function selectFlow(id) {
    if (state.editing && state.editFlowId !== id) {
      toast("Finish or discard your edit before switching flows.", "quiet");
      return;
    }
    if (state.detailInFlight) return;
    state.detailInFlight = true;
    try {
      const data = await api("/api/flows/" + encodeURIComponent(id));
      if (state.editing && state.editFlowId !== id) return;
      applyDetail(data.flow, { switchTab: true });
      renderRail(true);
    } catch (error) {
      if (error.status === 404) {
        if (state.selectedId === id) {
          state.selectedId = null;
          state.detail = null;
          state.editing = false;
          state.showOriginal = false;
          render();
        }
      } else if (error.status !== 0) {
        toast(error.message, "bad");
      }
    } finally {
      state.detailInFlight = false;
    }
  }

  function applyDetail(flow, options = {}) {
    const sameFlow = state.detail && flow.id === state.detail.id;
    const wasState = sameFlow ? state.detail.state : null;
    state.detail = flow;
    if (!flow.id) return;
    state.selectedId = flow.id;
    // Keep the rail's copy of this flow in step right away, so an action's result
    // (resend, drop, edit) shows in the list without waiting for the next list poll.
    const index = state.flows.findIndex((f) => f.id === flow.id);
    if (index >= 0 && typeof flow.pending === "boolean") {
      const prev = state.flows[index];
      state.flows[index] = {
        ...prev,
        state: flow.state,
        pending: flow.pending,
        modified: flow.modified,
        method: flow.method,
        url: flow.url,
        status_code: flow.status_code ?? null,
        reason: flow.reason ?? null,
        error: flow.error ?? null,
        updated_at: flow.updated_at,
        auto_forward_at: flow.auto_forward_at ?? null,
      };
      state.pending = state.flows.filter((f) => f.pending).length;
    }
    // Moves the user did not ask for (a response landing, a hold expiring) are reported
    // here, once, whichever poll noticed first. Action-driven changes call applyDetail
    // with fromAction and bring their own message instead.
    const wasPending = wasState === "intercepted" || wasState === "modified";
    const moved = sameFlow && !options.fromAction && flow.state !== wasState;
    const autoMoved = moved && wasPending && !isPendingFlow(flow);
    if (moved && !options.quiet) {
      if (wasState === "sending" && flow.state !== "sending") {
        if (flow.state === "responded") {
          toast("Response received for #" + flow.sequence + ".");
        } else if (flow.state === "dropped") {
          toast("Request #" + flow.sequence + " was dropped.");
        } else if (flow.state === "error") {
          toast("Request #" + flow.sequence + " failed: " + (flow.error || "unknown error"), "bad");
        }
      } else if (autoMoved) {
        if (flow.state === "responded") {
          toast("Request #" + flow.sequence + " was auto-forwarded. The response is in.");
        } else if (flow.state === "error") {
          toast("Request #" + flow.sequence + " failed: " + (flow.error || "unknown error"), "bad");
        } else if (flow.state === "dropped") {
          toast("Request #" + flow.sequence + " was dropped before it was sent.");
        }
      }
    }
    if (!sameFlow) {
      state.editing = false;
      state.editFlowId = null;
      state.showOriginal = false;
      state.timeoutNoted = false;
      state.deadline = 0;
    }
    if (options.switchTab) {
      state.tab = defaultTab(flow);
    } else if (options.afterSend || autoMoved) {
      state.tab = "response";
    } else if (state.editing && !isPendingFlow(flow)) {
      state.editing = false;
      state.editFlowId = null;
      toast("This request moved on before the edit was applied; the edit was discarded.", "bad");
    }
    render();
  }

  async function refreshSelected() {
    if (!state.selectedId || state.detailInFlight) return;
    const id = state.selectedId;
    state.detailInFlight = true;
    try {
      const data = await api("/api/flows/" + encodeURIComponent(id));
      if (state.selectedId !== id) return;
      let editDiscarded = false;
      if (state.editing && data.flow.id === state.editFlowId && !isPendingFlow(data.flow)) {
        state.editing = false;
        state.editFlowId = null;
        editDiscarded = true;
        toast("This request auto-forwarded before the edit was applied; the edit was discarded.", "bad");
      }
      const changed = JSON.stringify(data.flow) !== JSON.stringify(state.detail);
      if (changed) {
        // The discard notice above already explains what happened; no second toast.
        applyDetail(data.flow, { quiet: editDiscarded });
        renderRail(true);
      }
    } catch (error) {
      if (error.status === 404 && state.selectedId === id) {
        state.selectedId = null;
        state.detail = null;
        state.editing = false;
        render();
      }
    } finally {
      state.detailInFlight = false;
    }
  }

  // --------------------------------------------------------------- polling

  async function pollFlows() {
    if (state.listInFlight) return;
    state.listInFlight = true;
    try {
      const data = await api("/api/flows");
      state.serverOffset = data.server_time * 1000 - Date.now();
      applyFlows(data.flows || []);
      updateSub();
    } catch (_error) {} finally {
      state.listInFlight = false;
    }
  }

  function applyFlows(flows) {
    state.flows = flows;
    state.pending = flows.filter((f) => f.pending).length;
    state.total = flows.length;

    const pendingFlows = flows.filter((f) => f.pending);
    const newOnes = pendingFlows.filter((f) => !state.knownPending.has(f.id));
    state.knownPending = new Set(pendingFlows.map((f) => f.id));

    const selected = state.selectedId ? flows.find((f) => f.id === state.selectedId) : null;

    if (!selected) {
      // Nothing selected (first load, or the flow vanished): pick something useful.
      if (flows.length) {
        const newestPending = pendingFlows.length
          ? pendingFlows.reduce((a, b) => (a.sequence > b.sequence ? a : b))
          : null;
        const target = newestPending || flows[flows.length - 1];
        if (!state.editing) selectFlow(target.id);
      } else if (state.detail) {
        state.selectedId = null;
        state.detail = null;
        render();
      }
    } else if (state.detail && state.detail.id === selected.id) {
      const summaryMoved =
        selected.state !== state.detail.state ||
        selected.modified !== state.detail.modified ||
        (selected.status_code ?? null) !== (state.detail.response ? state.detail.response.status_code : null) ||
        (selected.error ?? null) !== (state.detail.error ?? null);
      if (summaryMoved) refreshSelected();
    }

    // A fresh request is waiting: bring it forward unless the user is mid-edit,
    // mid-action, or watching a response they just asked for.
    const initial = state.firstFlows;
    state.firstFlows = false;
    if (newOnes.length && !initial) {
      const newest = newOnes.reduce((a, b) => (a.sequence > b.sequence ? a : b));
      const watchingResponse = state.detail && state.detail.state === "sending";
      if (state.editing) {
        toast("Request #" + newest.sequence + " is waiting.", "quiet");
      } else if (!state.busy && !watchingResponse && state.selectedId !== newest.id) {
        selectFlow(newest.id);
      }
    }

    renderRail(false);
  }

  // ---------------------------------------------------------------- render

  function renderHeaders(container, headers) {
    container.textContent = "";
    if (!headers || headers.length === 0) {
      const empty = el("p", "headers-empty", "No headers.");
      container.appendChild(empty);
      return;
    }
    const frag = document.createDocumentFragment();
    for (const pair of headers) {
      frag.appendChild(el("div", "h-name", pair[0]));
      frag.appendChild(el("div", "h-value", pair[1]));
    }
    container.appendChild(frag);
  }

  function contentLooksJson(headers) {
    for (const pair of headers || []) {
      if (pair[0].toLowerCase() === "content-type" && pair[1].toLowerCase().includes("json")) return true;
    }
    return false;
  }

  function renderBody(pre, meta, body, headers) {
    pre.classList.remove("is-empty");
    if (body.body_binary) {
      pre.classList.add("is-empty");
      pre.textContent = "Binary body (" + fmtBytes(body.body_size) + "). Text preview is not available.";
      meta.textContent = fmtBytes(body.body_size) + " · binary";
      return;
    }
    const text = body.body_text || "";
    if (!text) {
      pre.classList.add("is-empty");
      pre.textContent = "No body.";
      meta.textContent = "empty";
      return;
    }
    let shown = text;
    let note = fmtBytes(body.body_size);
    if (contentLooksJson(headers)) {
      try {
        shown = JSON.stringify(JSON.parse(text), null, 2);
        note += " · JSON, pretty-printed";
      } catch (_err) {
        /* not valid JSON; show as-is */
      }
    }
    pre.textContent = shown;
    meta.textContent = note;
  }

  function renderSub() {
    const sub = $("flow-sub");
    const d = state.detail;
    if (!d) return;
    sub.classList.remove("is-counting");
    const now = nowServer();
    if (isPendingFlow(d)) {
      if (d.auto_forward_at) {
        const left = Math.max(0, Math.ceil((d.auto_forward_at * 1000 - now) / 1000));
        sub.textContent = "Auto-forwards in " + left + "s unless you act";
        sub.classList.add("is-counting");
      } else {
        sub.textContent = "Held until you resend or drop it.";
      }
    } else if (d.state === "sending") {
      const elapsed = (now - d.updated_at * 1000) / 1000;
      if (Date.now() > state.deadline && state.deadline > 0) {
        sub.textContent = "Still waiting after " + Math.round(elapsed) + "s — it will show up here when it arrives.";
      } else {
        sub.textContent = "Sent " + Math.max(0, elapsed).toFixed(1) + "s ago · waiting for the response";
        sub.classList.add("is-counting");
      }
    } else if (d.state === "responded") {
      sub.textContent = "Captured at " + fmtClock(d.created_at);
    } else if (d.state === "dropped") {
      sub.textContent = "Dropped — nothing was sent upstream.";
    } else if (d.state === "error") {
      sub.textContent = "Failed — " + (d.error || "unknown error");
    } else {
      sub.textContent = "";
    }
  }

  function updateSub() {
    if (state.detail) renderSub();
  }

  function setTab(tab) {
    if (tab === "response" && !canShowResponseTab()) return;
    state.tab = tab;
    render();
  }

  function canShowResponseTab() {
    return !!state.detail;
  }

  function renderNotice() {
    const notice = $("notice");
    const d = state.detail;
    notice.textContent = "";
    notice.classList.remove("is-bad");
    if (!d || state.editing) {
      notice.hidden = true;
      return;
    }
    if (state.showOriginal) {
      notice.hidden = false;
      notice.appendChild(el("span", "", "Showing the original, unmodified request."));
      const back = el("button", "link-btn", "Back to the edited request");
      back.type = "button";
      back.addEventListener("click", () => {
        state.showOriginal = false;
        render();
      });
      notice.appendChild(back);
      return;
    }
    if (d.state === "error" && d.error) {
      notice.hidden = false;
      notice.classList.add("is-bad");
      notice.appendChild(el("span", "", "Request failed: " + d.error));
      return;
    }
    notice.hidden = true;
  }

  function renderRequestView() {
    const d = state.detail;
    const original = state.showOriginal ? d.original : d.request;
    const headersBox = $("req-headers");
    const bodyPre = $("req-body");
    const meta = $("req-body-meta");

    // The request block itself: method + URL live in the header, so the panel
    // only carries headers and body.
    renderHeaders(headersBox, original.headers);
    renderBody(bodyPre, meta, original, original.headers);
  }

  function renderResponseView() {
    const d = state.detail;
    const hasResponse = !!d.response;
    $("response-view").hidden = !hasResponse;
    const empty = $("response-empty");
    empty.hidden = hasResponse;
    if (hasResponse) {
      const r = d.response;
      const status = $("resp-status");
      status.textContent = r.status_code + (r.reason ? " " + r.reason : "");
      status.classList.toggle("is-client", r.status_code >= 400 && r.status_code < 500);
      status.classList.toggle("is-server", r.status_code >= 500);
      renderHeaders($("resp-headers"), r.headers);
      renderBody($("resp-body"), $("resp-body-meta"), r, r.headers);
      return;
    }
    if (d.state === "intercepted" || d.state === "modified") {
      empty.textContent = "Nothing yet. This request is still held — resend or drop it to move things along.";
    } else if (d.state === "sending") {
      empty.textContent = "Sent. The response will land here as soon as the server answers.";
    } else if (d.state === "dropped") {
      empty.textContent = "The request was dropped before it reached the server, so there is no response.";
    } else if (d.state === "error") {
      empty.textContent = "The request failed: " + (d.error || "unknown error") + ".";
    } else {
      empty.textContent = "No response was recorded.";
    }
  }

  function renderEdit() {
    const form = $("request-edit");
    const view = $("request-view");
    form.hidden = !state.editing;
    view.hidden = state.editing;
    // While editing, the form carries its own actions; the top bar would only add noise.
    $("actions").hidden = state.editing;
    if (!state.editing) return;
    const d = state.detail;
    $("edit-body").disabled = d.request.body_binary;
    $("edit-body-note").textContent = d.request.body_binary
      ? "Binary body (" + fmtBytes(d.request.body_size) + ") — left untouched"
      : fmtBytes(d.request.body_size) + " · UTF-8 text";
  }

  function renderButtons() {
    const d = state.detail;
    const pending = isPendingFlow(d);
    const busy = state.busy;
    const sending = d.state === "sending";
    const editable = pending && state.editing;
    $("btn-send").disabled = busy || !pending;
    $("btn-edit").disabled = busy || !pending || state.editing || state.showOriginal;
    $("btn-save").disabled = busy;
    $("btn-original").disabled = busy || !(pending && d.modified) || state.editing || sending;
    $("btn-drop").disabled = busy || !pending;
  }

  function renderTabs() {
    const d = state.detail;
    const reqTab = $("tab-request");
    const respTab = $("tab-response");
    const badge = $("response-badge");

    if (state.tab === "response" && !canShowResponseTab()) state.tab = "request";
    const isReq = state.tab === "request";
    reqTab.setAttribute("aria-selected", isReq ? "true" : "false");
    respTab.setAttribute("aria-selected", isReq ? "false" : "true");
    $("panel-request").hidden = !isReq;
    $("panel-response").hidden = isReq;

    badge.hidden = false;
    badge.className = "tab-badge";
    if (d.response) {
      badge.textContent = String(d.response.status_code);
      if (d.response.status_code >= 500) badge.classList.add("is-bad");
      else if (d.response.status_code >= 400) badge.classList.add("is-live");
    } else if (d.state === "error") {
      badge.textContent = "error";
      badge.classList.add("is-bad");
    } else if (d.state === "dropped") {
      badge.textContent = "dropped";
    } else if (d.state === "sending") {
      badge.textContent = "waiting";
      badge.classList.add("is-live");
    } else {
      badge.hidden = true;
    }
  }

  function render() {
    const d = state.detail;
    $("idle").hidden = !!d;
    $("inspector").hidden = !d;
    if (!d) {
      return;
    }

    $("flow-seq").textContent = "#" + d.sequence;
    $("flow-method").textContent = d.request.method;
    $("flow-url").textContent = d.request.url;
    $("flow-url").title = d.request.url;

    const tag = tagFor(d);
    const chip = $("flow-chip");
    chip.textContent = tag.text;
    chip.className = "chip" + (tag.tone ? " is-" + tag.tone : "");

    renderNotice();
    renderSub();
    renderButtons();
    renderTabs();
    renderEdit();
    renderRequestView();
    renderResponseView();
  }

  // ---------------------------------------------------------------- actions

  function editPayload() {
    const d = state.detail;
    const payload = {
      method: $("edit-method").value,
      url: $("edit-url").value,
      headers_text: $("edit-headers").value,
    };
    if (!d.request.body_binary) payload.body_text = $("edit-body").value;
    return payload;
  }

  function showEditErrors(errors) {
    const box = $("edit-error");
    box.textContent = "";
    const list = Array.isArray(errors) ? errors : [String(errors || "That request is not valid.")];
    box.appendChild(el("div", "", "Nothing was sent. Fix the following:"));
    const ul = el("ul");
    for (const message of list) ul.appendChild(el("li", "", message));
    box.appendChild(ul);
    box.hidden = false;
    box.scrollIntoView({ block: "nearest" });
  }

  function clearEditErrors() {
    $("edit-error").hidden = true;
  }

  function startEdit() {
    const d = state.detail;
    if (!d || !isPendingFlow(d) || state.busy || state.editing) return;
    state.editing = true;
    state.editFlowId = d.id;
    state.showOriginal = false;
    $("edit-method").value = d.request.method;
    $("edit-url").value = d.request.url;
    $("edit-headers").value = d.request.headers.map((pair) => pair[0] + ": " + pair[1]).join("\n");
    $("edit-body").value = d.request.body_binary ? "" : d.request.body_text || "";
    clearEditErrors();
    render();
    const target = $("edit-url");
    target.focus();
    target.setSelectionRange(target.value.length, target.value.length);
  }

  function discardEdit() {
    if (!state.editing) return;
    state.editing = false;
    state.editFlowId = null;
    clearEditErrors();
    render();
  }

  async function handleActionError(error) {
    if (error.status === 422) {
      showEditErrors((error.data && error.data.errors) || [error.message]);
      return;
    }
    if (error.status === 409) {
      state.editing = false;
      state.editFlowId = null;
      clearEditErrors();
      if (error.data && error.data.flow) {
        applyDetail(error.data.flow);
        renderRail(true);
      } else {
        refreshSelected();
      }
      toast(error.message, "bad");
      return;
    }
    if (error.status === 404) {
      toast(error.message, "bad");
      state.selectedId = null;
      state.detail = null;
      state.editing = false;
      render();
      return;
    }
    toast(error.message || "Something went wrong.", "bad");
  }

  async function runResend(withEdits) {
    const d = state.detail;
    if (!d || state.busy || !isPendingFlow(d)) return;
    const payload = withEdits && state.editing ? editPayload() : {};
    state.busy = true;
    clearEditErrors();
    renderButtons();
    try {
      const data = await api("/api/flows/" + encodeURIComponent(d.id) + "/resend", {
        method: "POST",
        body: payload,
      });
      state.editing = false;
      state.editFlowId = null;
      state.showOriginal = false;
      state.deadline = Date.now() + RESPONSE_TIMEOUT_MS;
      applyDetail(data.flow, { afterSend: true, fromAction: true });
      renderRail(true);
    } catch (error) {
      await handleActionError(error);
    } finally {
      state.busy = false;
      render();
    }
  }

  async function runApply() {
    const d = state.detail;
    if (!d || !state.editing || state.busy) return;
    state.busy = true;
    clearEditErrors();
    renderButtons();
    try {
      const data = await api("/api/flows/" + encodeURIComponent(d.id) + "/request", {
        method: "POST",
        body: editPayload(),
      });
      state.editing = false;
      state.editFlowId = null;
      applyDetail(data.flow, { fromAction: true });
      renderRail(true);
      toast("Changes applied. The request is still held.", "quiet");
    } catch (error) {
      await handleActionError(error);
    } finally {
      state.busy = false;
      render();
    }
  }

  async function runDrop() {
    const d = state.detail;
    if (!d || state.busy || !isPendingFlow(d)) return;
    state.busy = true;
    renderButtons();
    try {
      const data = await api("/api/flows/" + encodeURIComponent(d.id) + "/drop", { method: "POST" });
      state.editing = false;
      state.editFlowId = null;
      state.showOriginal = false;
      applyDetail(data.flow, { fromAction: true });
      renderRail(true);
      toast("Request #" + data.flow.sequence + " dropped. Nothing was sent upstream.");
    } catch (error) {
      await handleActionError(error);
    } finally {
      state.busy = false;
      render();
    }
  }

  async function runSave() {
    const d = state.detail;
    if (!d || state.busy) return;
    const payload = state.editing ? editPayload() : {};
    state.busy = true;
    clearEditErrors();
    renderButtons();
    try {
      const data = await api("/api/flows/" + encodeURIComponent(d.id) + "/save", {
        method: "POST",
        body: payload,
      });
      state.editing = false;
      state.editFlowId = null;
      applyDetail(data.flow, { fromAction: true });
      renderRail(true);
      toast("Saved to " + data.path);
    } catch (error) {
      await handleActionError(error);
    } finally {
      state.busy = false;
      render();
    }
  }

  function toggleOriginal() {
    const d = state.detail;
    if (!d || !isPendingFlow(d) || !d.modified || state.editing || state.busy) return;
    state.showOriginal = !state.showOriginal;
    render();
  }

  // ------------------------------------------------------------- fast poll

  let sendingPollBusy = false;
  let lastSlowPoll = 0;
  async function pollSending() {
    const d = state.detail;
    if (!d || d.state !== "sending" || sendingPollBusy) return;
    // After the response timeout, keep watching at a calmer pace.
    if (state.deadline > 0 && Date.now() > state.deadline + 1500) {
      if (Date.now() - lastSlowPoll < 1500) return;
      lastSlowPoll = Date.now();
    }
    sendingPollBusy = true;
    const id = d.id;
    try {
      const data = await api("/api/flows/" + encodeURIComponent(id));
      if (state.selectedId === id && data.flow.state !== "sending") {
        // applyDetail() reports the settled state (see the toast there).
        applyDetail(data.flow);
        renderRail(true);
      } else if (state.selectedId === id && data.flow.state === "sending") {
        if (Date.now() > state.deadline) {
          if (!state.timeoutNoted) {
            state.timeoutNoted = true;
            toast("Still waiting after " + Math.round(RESPONSE_TIMEOUT_MS / 1000) + "s. It will show up here when it arrives.", "quiet");
          }
          state.detail = data.flow;
          renderSub();
        }
      }
    } catch (_error) {
      /* the regular list poll handles connectivity */
    } finally {
      sendingPollBusy = false;
    }
  }

  // ----------------------------------------------------------------- events

  function bind() {
    $("btn-send").addEventListener("click", () => runResend(true));
    $("btn-edit").addEventListener("click", startEdit);
    $("btn-apply").addEventListener("click", runApply);
    $("btn-discard").addEventListener("click", discardEdit);
    $("btn-drop").addEventListener("click", runDrop);
    $("btn-save").addEventListener("click", runSave);
    $("btn-original").addEventListener("click", toggleOriginal);
    $("request-edit").addEventListener("submit", (event) => {
      event.preventDefault();
      runResend(true);
    });
    $("tab-request").addEventListener("click", () => setTab("request"));
    $("tab-response").addEventListener("click", () => setTab("response"));
    $("filter").addEventListener("input", (event) => {
      state.filter = event.target.value;
      renderRail(false);
    });
    $("btn-copy-curl").addEventListener("click", async () => {
      const text = $("idle-curl").textContent;
      try {
        await navigator.clipboard.writeText(text);
        toast("Copied the curl command.");
      } catch (_err) {
        toast("Copy failed — select the command and copy it manually.", "quiet");
      }
    });

    document.addEventListener("keydown", (event) => {
      const target = event.target;
      const typing =
        target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.isContentEditable);
      if (event.key === "Escape" && state.editing) {
        event.preventDefault();
        discardEdit();
        return;
      }
      if (typing || event.metaKey || event.ctrlKey || event.altKey) return;
      const d = state.detail;
      if (!d) return;
      const key = event.key.toLowerCase();
      if (key === "r") {
        event.preventDefault();
        runResend(true);
      } else if (key === "e") {
        event.preventDefault();
        startEdit();
      } else if (key === "s") {
        event.preventDefault();
        runSave();
      } else if (key === "d") {
        event.preventDefault();
        runDrop();
      } else if (key === "o") {
        event.preventDefault();
        toggleOriginal();
      } else if (key === "arrowdown" || key === "arrowup") {
        if (state.editing) return;
        event.preventDefault();
        moveSelection(key === "arrowdown" ? 1 : -1);
      }
    });
  }

  function moveSelection(delta) {
    const groups = visibleFlows();
    const order = [...groups.pending, ...groups.history];
    if (!order.length) return;
    let index = order.findIndex((flow) => flow.id === state.selectedId);
    if (index < 0) index = 0;
    else index = Math.min(order.length - 1, Math.max(0, index + delta));
    const next = order[index];
    if (next && next.id !== state.selectedId) selectFlow(next.id);
  }

  // ------------------------------------------------------------------- boot

  function init() {
    if (boot.browser_launched === false) {
      $("idle-intro").textContent = "Point any client at";
    }
    $("idle-proxy").textContent = PROXY_URL;
    $("idle-curl").textContent = "curl -x " + PROXY_URL + " https://example.com";
    if (boot.intercept_all) {
      $("idle-note").textContent =
        "Intercept-all is on: every request is held, including page assets and browser background noise. Expect a busy queue.";
    }
    bind();
    render();
    pollFlows();
    setInterval(pollFlows, POLL_MS);
    setInterval(pollSending, 400);
    setInterval(updateSub, 300);
  }

  document.addEventListener("DOMContentLoaded", init);
})();
