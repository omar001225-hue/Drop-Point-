// This page uses browser features that are already built in, so no extra JavaScript library is needed.
// WebSocket keeps the live connection open so the host can send updates at any time.
// fetch sends normal HTTP requests, such as the file upload and host information request.
// FormData puts the sender, receivers and selected file together for one upload.
// JSON changes JavaScript objects into text before they travel through the WebSocket.

let myId = null;
let myName = null;
let websocket = null;
let peopleList = [];
let pingTimer = null;
let isHost = false;
let initialRecipientSelectionDone = false;
let pendingTextShare = null;
let recentTransfers = [];
let hostInfo = null;
let sessionTarget = null;
let sessionDisplayName = null;
let shouldReconnect = false;
let hasJoinedSession = false;
let reconnectTimer = null;
let reconnectAttempts = 0;
let lastPongAt = 0;

const MAX_FILE_BYTES = 200 * 1024 * 1024;
const MAX_RECENT_ITEMS = 12;
const HEARTBEAT_INTERVAL_MS = 10000;
const HEARTBEAT_TIMEOUT_MS = 45000;
const MAX_RECONNECT_ATTEMPTS = 8;

function getElement(id) {
  return document.getElementById(id);
}

function formatSize(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / (1024 * 1024)).toFixed(1) + " MB";
}

function showStatus(message, cssClass) {
  const statusLine = getElement("status");
  statusLine.textContent = message || "";
  statusLine.className = "status " + (cssClass || "");
}

function sendToServer(message) {
  if (!websocket || websocket.readyState !== WebSocket.OPEN) {
    showStatus("You are not connected to the session. Please rejoin.", "bad");
    return;
  }
  websocket.send(JSON.stringify(message));
}

function normalizeHostAddress(value) {
  const raw = (value || "").trim();
  if (!raw) return new URL(location.href);

  const candidate = /^[a-z][a-z0-9+.-]*:\/\//i.test(raw)
    ? raw
    : location.protocol + "//" + raw;

  const target = new URL(candidate);
  if (target.protocol !== "http:" && target.protocol !== "https:") {
    throw new Error("Enter a valid host address, such as 192.168.1.5:8000.");
  }
  if (!target.host) {
    throw new Error("Enter a host address, such as 192.168.1.5:8000.");
  }
  return target;
}

function loadHostAddress() {
  fetch("/api/info")
    .then(function (response) { return response.json(); })
    .then(function (info) {
      hostInfo = info;
      if (!getElement("hostAddress").value.trim()) {
        getElement("hostAddress").value = info.ip + ":" + info.port;
      }
    })
    .catch(function () {
      getElement("hostAddress").value = location.host;
    });
}

function clearConnectionTimers() {
  clearInterval(pingTimer);
  clearTimeout(reconnectTimer);
  pingTimer = null;
  reconnectTimer = null;
}

function connectToSession() {
  if (!sessionTarget || !shouldReconnect) return;

  const socketProtocol = sessionTarget.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(socketProtocol + "//" + sessionTarget.host + "/ws");
  websocket = socket;

  socket.onopen = function () {
    if (websocket !== socket) return;

    // The server needs the display name first so it can add this device to the session.
    socket.send(JSON.stringify({ type: "join", name: sessionDisplayName }));
  };

  socket.onmessage = function (event) {
    if (websocket !== socket) return;

    let message;
    try {
      message = JSON.parse(event.data);
    } catch (error) {
      showStatus("The host sent an unreadable message.", "bad");
      return;
    }

    handleServerMessage(message);
  };

  socket.onclose = function () {
    if (websocket !== socket) return;

    clearInterval(pingTimer);
    pingTimer = null;
    websocket = null;

    if (shouldReconnect && hasJoinedSession) {
      myId = null;
      scheduleReconnect();
    } else if (shouldReconnect) {
      shouldReconnect = false;
      getElement("joinErr").textContent = "Could not join the session. Check the host address and Wi-Fi.";
    }
  };

  socket.onerror = function () {
    if (hasJoinedSession) {
      showStatus("The connection was interrupted. Trying to reconnect...", "bad");
    } else {
      getElement("joinErr").textContent = "Could not reach the host. Check the address and Wi-Fi.";
    }
  };
}

function scheduleReconnect() {
  if (!shouldReconnect || reconnectTimer) return;

  if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
    shouldReconnect = false;
    hasJoinedSession = false;
    myId = null;
    clearConnectionTimers();

    getElement("app").hidden = true;
    getElement("join").hidden = false;
    document.body.classList.remove("in-session");
    getElement("name").value = sessionDisplayName || "";
    getElement("joinErr").textContent = "Could not restore the connection. Check your Wi-Fi and join again.";
    return;
  }

  // Wait a little longer after each failed attempt, so we do not keep hitting the host.
  const delay = Math.min(1000 * Math.pow(2, reconnectAttempts), 10000);
  reconnectAttempts += 1;

  showStatus("Connection lost. Reconnecting in " + Math.ceil(delay / 1000) + " seconds...", "bad");

  reconnectTimer = setTimeout(function () {
    reconnectTimer = null;
    connectToSession();
  }, delay);
}

function joinSession() {
  const name = getElement("name").value.trim();
  getElement("joinErr").textContent = "";

  if (name === "") {
    getElement("joinErr").textContent = "Enter a display name to join.";
    getElement("name").focus();
    return;
  }

  let target;
  try {
    const enteredAddress = getElement("hostAddress").value.trim();
    const defaultLanAddress = hostInfo ? hostInfo.ip + ":" + hostInfo.port : "";

    // When the host laptop opened its own page through localhost, keep the
    // socket on that loopback address so the existing host detection remains valid.
    if (hostInfo && hostInfo.is_host && enteredAddress === defaultLanAddress) {
      target = new URL(location.href);
    } else {
      target = normalizeHostAddress(enteredAddress);
    }
  } catch (error) {
    getElement("joinErr").textContent = error.message;
    getElement("hostAddress").focus();
    return;
  }

  // Close an older connection before starting a new one.
  shouldReconnect = false;
  const oldSocket = websocket;
  websocket = null;
  if (oldSocket && oldSocket.readyState < WebSocket.CLOSING) oldSocket.close();

  clearConnectionTimers();
  sessionTarget = target;
  sessionDisplayName = name;
  hasJoinedSession = false;
  reconnectAttempts = 0;
  shouldReconnect = true;

  connectToSession();
}

function handleServerMessage(message) {
  if (message.type === "joined") {
    const wasReconnecting = hasJoinedSession && myId === null;
    myId = message.id;
    myName = message.name;
    isHost = Boolean(message.is_host);
    hasJoinedSession = true;
    shouldReconnect = true;
    reconnectAttempts = 0;
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
    lastPongAt = Date.now();

    getElement("join").hidden = true;
    getElement("app").hidden = false;
    document.body.classList.add("in-session");
    getElement("me").textContent = myName + (isHost ? " · Host" : " · You");
    getElement("endBtn").hidden = false;

    let target;
    try {
      target = normalizeHostAddress(getElement("hostAddress").value);
      getElement("hostUrl").textContent = isHost && hostInfo
        ? hostInfo.ip + ":" + hostInfo.port
        : target.host;
    } catch (error) {
      getElement("hostUrl").textContent = location.host;
    }

    clearInterval(pingTimer);
    pingTimer = setInterval(function () {
      if (!websocket || websocket.readyState !== WebSocket.OPEN) return;

      // If the host has not answered for too long, close this socket and let the reconnect code try again.
      if (Date.now() - lastPongAt > HEARTBEAT_TIMEOUT_MS) {
        showStatus("The host stopped responding. Reconnecting...", "bad");
        websocket.close();
        return;
      }

      websocket.send(JSON.stringify({ type: "ping" }));
    }, HEARTBEAT_INTERVAL_MS);

    if (wasReconnecting) showStatus("Connection restored.", "good");

  } else if (message.type === "pong") {
    // A pong tells us that the host is still receiving our heartbeat messages.
    lastPongAt = Date.now();

  } else if (message.type === "roster") {
    peopleList = message.participants || [];
    showPeople();

  } else if (message.type === "error") {
    if (myId !== null || hasJoinedSession) {
      showStatus(message.message, "bad");
    } else {
      getElement("joinErr").textContent = message.message;
    }

  } else if (message.type === "share_ack") {
    const count = Number(message.count) || 0;
    showStatus("Sent " + message.kind + " to " + count + (count === 1 ? " device." : " devices."), "good");
    if (pendingTextShare) {
      addRecentTransfer({
        id: "text-sent-" + Date.now(),
        type: pendingTextShare.kind === "link" ? "link" : "text",
        title: pendingTextShare.kind === "link" ? "Shared link" : "Shared " + pendingTextShare.kind,
        detail: "Sent to " + count + (count === 1 ? " device" : " devices"),
        copyText: pendingTextShare.text,
        statusText: "Sent"
      });
      pendingTextShare = null;
    }

  } else if (message.type === "text_received") {
    showTextCard(message);

  } else if (message.type === "file_request") {
    showFileRequestCard(message);

  } else if (message.type === "file_ready") {
    showFileReadyCard(message);

  } else if (message.type === "file_result") {
    const resultText = message.accepted ? " accepted " : " declined ";
    showStatus(message.to_name + resultText + message.filename + ".", message.accepted ? "good" : "bad");
    updateOutgoingTransfer(message);

  } else if (message.type === "session_closed") {
    showStatus(message.message || "The host ended the session.", "bad");
    shouldReconnect = false;
    hasJoinedSession = false;
    sessionTarget = null;
    sessionDisplayName = null;
    myId = null;
    isHost = false;
    clearConnectionTimers();

    const oldSocket = websocket;
    websocket = null;
    if (oldSocket && oldSocket.readyState < WebSocket.CLOSING) oldSocket.close();

    getElement("app").hidden = true;
    getElement("join").hidden = false;
    document.body.classList.remove("in-session");
  }
}

function getSelectedIds() {
  const checked = document.querySelectorAll("#roster input:checked");
  const ids = [];
  for (let i = 0; i < checked.length; i++) ids.push(checked[i].value);
  return ids;
}

function updateRecipientLabel() {
  const selectedIds = getSelectedIds();
  const selectedNames = [];

  for (let i = 0; i < peopleList.length; i++) {
    if (selectedIds.includes(peopleList[i].id)) selectedNames.push(peopleList[i].name);
  }

  let label = "a device";
  if (selectedNames.length === 1) label = selectedNames[0];
  else if (selectedNames.length > 1) label = selectedNames.length + " devices";

  getElement("selectedRecipientLabel").textContent = label;
}

function showPeople() {
  const list = getElement("roster");
  const alreadySelected = getSelectedIds();
  list.replaceChildren();

  const others = peopleList.filter(function (person) { return person.id !== myId; });
  getElement("participantCount").textContent = String(others.length);
  getElement("empty").hidden = others.length > 0;

  let firstAvailableId = others.length ? others[0].id : null;

  for (let i = 0; i < others.length; i++) {
    const person = others[i];
    const listItem = document.createElement("li");
    listItem.className = "participant-item";

    const label = document.createElement("label");
    label.className = "participant-row";

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.className = "participant-check";
    checkbox.value = person.id;
    checkbox.checked = alreadySelected.includes(person.id) || (!initialRecipientSelectionDone && person.id === firstAvailableId);

    const copy = document.createElement("span");
    copy.className = "participant-copy";

    const name = document.createElement("span");
    name.className = "participant-name";
    name.textContent = person.name;

    const detail = document.createElement("span");
    detail.className = "participant-detail";
    detail.textContent = person.is_host ? "Host device" : "Available";

    const selected = document.createElement("span");
    selected.className = "selected-label";
    selected.textContent = checkbox.checked ? "Selected" : "";

    copy.append(name, detail);
    label.append(checkbox, copy, selected);
    listItem.append(label);
    list.append(listItem);

    function syncRow() {
      label.classList.toggle("selected", checkbox.checked);
      selected.textContent = checkbox.checked ? "Selected" : "";
      updateRecipientLabel();
    }

    checkbox.addEventListener("change", function () {
      initialRecipientSelectionDone = true;
      syncRow();
    });

    label.classList.toggle("selected", checkbox.checked);
  }

  if (others.length > 0) initialRecipientSelectionDone = true;
  updateRecipientLabel();
}

function getReceivers() {
  const receivers = getSelectedIds();
  if (receivers.length === 0) showStatus("Select at least one participant first.", "bad");
  return receivers;
}

function addRecentTransfer(item) {
  const existingIndex = recentTransfers.findIndex(function (transfer) { return transfer.id === item.id; });
  if (existingIndex >= 0) {
    recentTransfers[existingIndex] = Object.assign({}, recentTransfers[existingIndex], item);
  } else {
    recentTransfers.unshift(item);
  }
  recentTransfers = recentTransfers.slice(0, MAX_RECENT_ITEMS);
  renderRecentTransfers();
}

function renderRecentTransfers() {
  const list = getElement("recentTransfers");
  list.replaceChildren();

  if (recentTransfers.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-recent";
    empty.textContent = "Your sent and received files, links, and messages will appear here.";
    list.append(empty);
    return;
  }

  for (let i = 0; i < recentTransfers.length; i++) {
    const item = recentTransfers[i];
    const row = document.createElement("div");
    row.className = "transfer-item";

    const icon = document.createElement("span");
    icon.className = "transfer-icon";
    icon.textContent = item.type === "file" ? "▤" : (item.type === "link" ? "↗" : "≡");

    const copy = document.createElement("span");
    copy.className = "transfer-copy";

    const title = document.createElement("strong");
    title.className = "transfer-title";
    title.textContent = item.title || item.filename || "Shared item";

    const detail = document.createElement("span");
    detail.className = "transfer-detail";
    detail.textContent = item.detail || "";

    copy.append(title, detail);
    row.append(icon, copy);

    if (item.downloadUrl) {
      const action = document.createElement("a");
      action.className = "transfer-action";
      action.href = item.downloadUrl;
      action.download = item.filename || "";
      action.textContent = "Download";
      row.append(action);
    } else if (typeof item.copyText === "string") {
      const action = document.createElement("button");
      action.className = "transfer-action";
      action.type = "button";
      action.textContent = "Copy";
      action.addEventListener("click", function () { copyText(item.copyText); });
      row.append(action);
    } else {
      const status = document.createElement("span");
      status.className = "transfer-status";
      status.textContent = item.statusText || "Sent";
      row.append(status);
    }

    list.append(row);
  }
}

function copyText(value) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(value).then(function () {
      showStatus("Copied to clipboard.", "good");
    }).catch(function () {
      fallbackCopy(value);
    });
  } else {
    fallbackCopy(value);
  }
}

function fallbackCopy(value) {
  const temporary = document.createElement("textarea");
  temporary.value = value;
  temporary.style.position = "fixed";
  temporary.style.opacity = "0";
  document.body.append(temporary);
  temporary.select();
  try {
    document.execCommand("copy");
    showStatus("Copied to clipboard.", "good");
  } catch (error) {
    showStatus("Could not copy this item.", "bad");
  }
  temporary.remove();
}

function updateOutgoingTransfer(message) {
  for (let i = 0; i < recentTransfers.length; i++) {
    const item = recentTransfers[i];
    if (item.direction === "outgoing" && item.filename === message.filename && item.recipient === message.to_name && item.statusText === "Waiting") {
      item.statusText = message.accepted ? "Accepted" : "Declined";
      item.detail = (message.accepted ? "Accepted by " : "Declined by ") + message.to_name;
      break;
    }
  }
  renderRecentTransfers();
}

function showTextCard(message) {
  const isLink = message.kind === "link" && /^https?:\/\//i.test(message.text);
  addRecentTransfer({
    id: "received-text-" + Date.now() + "-" + Math.random().toString(16).slice(2, 6),
    type: isLink ? "link" : "text",
    title: isLink ? "Link from " + message.from_name : message.kind + " from " + message.from_name,
    detail: message.text.length > 92 ? message.text.slice(0, 89) + "..." : message.text,
    copyText: message.text,
    statusText: "Received"
  });
  showStatus("New " + message.kind + " received from " + message.from_name + ".", "good");
}

function showFileRequestCard(message) {
  const card = document.createElement("article");
  card.className = "incoming-request";
  card.dataset.transferId = message.transfer_id;

  const icon = document.createElement("span");
  icon.className = "request-icon";
  icon.textContent = "⇩";

  const copy = document.createElement("div");
  copy.className = "request-copy";

  const from = document.createElement("span");
  from.className = "request-title";
  from.textContent = "Incoming from " + message.from_name;

  const filename = document.createElement("strong");
  filename.className = "request-file";
  filename.textContent = message.filename;

  const meta = document.createElement("span");
  meta.className = "request-meta";
  meta.textContent = formatSize(message.size);

  copy.append(from, filename, meta);

  const actions = document.createElement("div");
  actions.className = "request-actions";

  const decline = document.createElement("button");
  decline.type = "button";
  decline.textContent = "Decline";

  const accept = document.createElement("button");
  accept.type = "button";
  accept.className = "accept-button";
  accept.textContent = "Accept";

  function answer(accepted) {
    sendToServer({ type: "file_response", transfer_id: message.transfer_id, accept: accepted });
    if (accepted) {
      const note = document.createElement("p");
      note.className = "request-note";
      note.textContent = "Accepted — preparing your download...";
      actions.replaceWith(note);
    } else {
      card.remove();
      addRecentTransfer({
        id: message.transfer_id,
        type: "file",
        title: message.filename,
        detail: "Declined from " + message.from_name + " · " + formatSize(message.size),
        statusText: "Declined"
      });
    }
  }

  decline.addEventListener("click", function () { answer(false); });
  accept.addEventListener("click", function () { answer(true); });
  actions.append(decline, accept);
  card.append(icon, copy, actions);
  getElement("incomingRequests").prepend(card);
  showStatus("Incoming file from " + message.from_name + ".", "good");
}

function showFileReadyCard(message) {
  const oldRequest = document.querySelector('[data-transfer-id="' + message.transfer_id + '"]');
  if (oldRequest) oldRequest.remove();

  addRecentTransfer({
    id: message.transfer_id,
    type: "file",
    title: message.filename,
    filename: message.filename,
    detail: "From " + message.from_name + " · " + formatSize(message.size),
    downloadUrl: message.url,
    statusText: "Ready"
  });
  showStatus(message.filename + " is ready to download.", "good");
}

function waitForNewSessionId(previousId, timeoutMs) {
  return new Promise(function (resolve) {
    const startedAt = Date.now();

    function checkConnection() {
      const isReady = myId && myId !== previousId &&
        websocket && websocket.readyState === WebSocket.OPEN;

      if (isReady) {
        resolve(true);
      } else if (Date.now() - startedAt >= timeoutMs) {
        resolve(false);
      } else {
        setTimeout(checkConnection, 250);
      }
    }

    checkConnection();
  });
}

async function uploadFile(file) {
  const receivers = getReceivers();
  if (receivers.length === 0) return;

  if (!file) {
    showStatus("Choose a file first.", "bad");
    return;
  }
  if (file.size > MAX_FILE_BYTES) {
    showStatus("File is larger than the 200 MB limit.", "bad");
    return;
  }

  const originalSenderId = myId;
  const formData = new FormData();
  formData.append("sender_id", originalSenderId);
  formData.append("to", receivers.join(","));
  formData.append("file", file);

  showStatus("Uploading " + file.name + " (" + formatSize(file.size) + ")...", "");
  getElement("sendFile").disabled = true;

  try {
    let response = await fetch("/api/upload", { method: "POST", body: formData });
    let result = await response.json();

    // A large upload can finish after a brief Wi-Fi drop. If the old session ID
    // expired, wait for the automatic reconnect and try once with the new ID.
    const senderSessionExpired =
      response.status === 404 &&
      result.detail &&
      result.detail.indexOf("not part of this session") !== -1;

    if ((response.status === 409 && result.retry_after_reconnect) || senderSessionExpired) {
      showStatus("Connection restored. Retrying the upload...", "");
      const reconnected = await waitForNewSessionId(originalSenderId, 60000);
      if (!reconnected) {
        throw new Error("The connection could not be restored. Please rejoin and send the file again.");
      }

      const retryFormData = new FormData();
      retryFormData.append("sender_id", myId);
      retryFormData.append("to", receivers.join(","));
      retryFormData.append("file", file);
      response = await fetch("/api/upload", { method: "POST", body: retryFormData });
      result = await response.json();
    }

    if (!response.ok) throw new Error(result.detail || "Upload failed.");

    for (let i = 0; i < result.transfers.length; i++) {
      const transfer = result.transfers[i];
      addRecentTransfer({
        id: transfer.transfer_id,
        type: "file",
        title: result.filename,
        filename: result.filename,
        recipient: transfer.to,
        direction: "outgoing",
        detail: "Sent to " + transfer.to + " · " + formatSize(result.size),
        statusText: "Waiting"
      });
    }

    showStatus("File request sent. Waiting for the recipient to accept.", "good");
    getElement("fileInput").value = "";
    updateFileSelection(null);
  } catch (error) {
    showStatus(error.message, "bad");
  } finally {
    getElement("sendFile").disabled = false;
  }
}

function updateFileSelection(file) {
  if (file) {
    getElement("filePrompt").textContent = file.name;
    getElement("fileMeta").textContent = formatSize(file.size) + " · Ready to send";
    getElement("fileDropzone").classList.add("has-file");
  } else {
    getElement("filePrompt").textContent = "Choose a file to send";
    getElement("fileMeta").textContent = "PDFs, images, documents, audio, or video";
    getElement("fileDropzone").classList.remove("has-file");
  }
}

getElement("joinBtn").addEventListener("click", joinSession);
getElement("name").addEventListener("keydown", function (event) {
  if (event.key === "Enter") joinSession();
});
getElement("hostAddress").addEventListener("keydown", function (event) {
  if (event.key === "Enter") joinSession();
});

getElement("hostNewSession").addEventListener("click", function (event) {
  event.preventDefault();
  const localAddress = new URL(location.href);
  localAddress.hostname = "localhost";
  localAddress.pathname = "/";
  localAddress.search = "";
  localAddress.hash = "";
  window.open(localAddress.origin, "_blank", "noopener");
});

getElement("fileInput").addEventListener("change", function () {
  updateFileSelection(getElement("fileInput").files[0] || null);
});
getElement("sendFile").addEventListener("click", function () {
  uploadFile(getElement("fileInput").files[0]);
});

const dropzone = getElement("fileDropzone");
["dragenter", "dragover"].forEach(function (eventName) {
  dropzone.addEventListener(eventName, function (event) {
    event.preventDefault();
    dropzone.classList.add("drag-over");
  });
});
["dragleave", "drop"].forEach(function (eventName) {
  dropzone.addEventListener(eventName, function (event) {
    event.preventDefault();
    dropzone.classList.remove("drag-over");
  });
});
dropzone.addEventListener("drop", function (event) {
  const files = event.dataTransfer && event.dataTransfer.files;
  if (files && files.length) {
    getElement("fileInput").files = files;
    updateFileSelection(files[0]);
  }
});

getElement("sendText").addEventListener("click", function () {
  const receivers = getReceivers();
  const text = getElement("textBody").value.trim();
  if (receivers.length === 0) return;
  if (text === "") {
    showStatus("Write something to send first.", "bad");
    getElement("textBody").focus();
    return;
  }

  pendingTextShare = { kind: getElement("kind").value, text: text };
  sendToServer({ type: "share_text", to: receivers, kind: pendingTextShare.kind, text: text });
  getElement("textBody").value = "";
});

getElement("endBtn").addEventListener("click", function () {
  if (isHost) {
    if (confirm("End the session for everyone?")) {
      fetch("/api/shutdown", { method: "POST" });
    }
    return;
  }

  shouldReconnect = false;
  hasJoinedSession = false;
  sessionTarget = null;
  sessionDisplayName = null;
  myId = null;
  clearConnectionTimers();

  const oldSocket = websocket;
  websocket = null;
  if (oldSocket && oldSocket.readyState < WebSocket.CLOSING) oldSocket.close();

  getElement("app").hidden = true;
  getElement("join").hidden = false;
  document.body.classList.remove("in-session");
  getElement("joinErr").textContent = "";
  getElement("name").value = "";
  showStatus("", "");
  recentTransfers = [];
  renderRecentTransfers();
  getElement("incomingRequests").replaceChildren();
  initialRecipientSelectionDone = false;
});

const tabButtons = document.querySelectorAll(".tabs button");
for (let i = 0; i < tabButtons.length; i++) {
  tabButtons[i].addEventListener("click", function () {
    const chosenTab = tabButtons[i].dataset.tab;
    for (let j = 0; j < tabButtons.length; j++) {
      const selected = tabButtons[j] === tabButtons[i];
      tabButtons[j].classList.toggle("on", selected);
      tabButtons[j].setAttribute("aria-selected", selected ? "true" : "false");
    }
    ["file", "text", "board"].forEach(function (tabName) {
      getElement("tab-" + tabName).hidden = tabName !== chosenTab;
    });
  });
}

// The whiteboard still sends its PNG through the existing file-upload endpoint.
setupWhiteboard(getElement("tab-board"), uploadFile);
loadHostAddress();
renderRecentTransfers();

// This file runs in each person's browser. It joins the session, keeps the live
// connection active, shows connected devices, and sends or receives shared items.
// File data travels through the HTTP upload route, while session updates use WebSocket.
