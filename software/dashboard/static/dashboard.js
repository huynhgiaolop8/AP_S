import {plot} from "./charts.js";

const $ = id => document.getElementById(id);
const icons = {
  pulse: "M1 12h4l3-8 4 16 4-13 3 5h4",
  chip: "M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
  person: "M8 8a4 4 0 1 0 8 0 4 4 0 0 0-8 0M4 21a8 7 0 0 1 16 0M3 3v4m18-4v4",
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  activity: "M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2M6 11h3l2-4 2 8 2-4h3M12 18v3m-4 0h8",
  cable: "M8 8V3m8 5V3M5 8h14v3a7 7 0 0 1-14 0zM12 18v4",
  refresh: "M20 10a8 8 0 0 0-14-4L3 9m0-6v6h6m-5 5a8 8 0 0 0 14 4l3-3m0 6v-6h-6",
  play: "M6 4v16l14-8z",
  stop: "M5 5h14v14H5z",
  close: "m6 6 12 12M6 18 18 6",
  bars: "M4 20v-3m5 3v-7m5 7V9m5 11V4",
};
const pages = {mcu: "Giám sát MCU", single: "Phát hiện người", system: "Toàn hệ thống", operation: "Trạng thái Rx"};
const labels = {
  offline: "Ngoại tuyến", connecting: "Đang nối", idle: "Sẵn sàng", scanning: "Đang quét",
  starting: "Đang mở", live: "Đang thu", status: "Trực tuyến",
};
const stages = {
  uncalibrated: "Chưa đo nền", calibrating: "Đang đo nền", waiting: "Chờ đủ mẫu",
  stale: "Dữ liệu đã cũ",
};
const transportNames = {usb: "USB · UART", simulate: "Mô phỏng", rs485: "RS485"};
const dash = "—";
let page, state, selected = 1, lastView, healthy = false;
let generation = 0, timer, busy = false;
const drafts = new Map();
const online = row => !["offline", "connecting"].includes(row.state);
const display = (value, unit = "", digits = 0) => value == null ? dash : value.toFixed(digits) + unit;
const age = seconds => seconds == null ? "Chưa có mẫu" : seconds < 1 ? "Vừa cập nhật" : `${Math.floor(seconds)} giây trước`;

function setText(element, text) {
  if (element.textContent !== text) element.textContent = text;
}
function message(id, text = "") {
  setText($(id), text);
  $(id).hidden = !text;
}
function indicator(el, label, tone) {
  el.className = "indicator " + tone;
  setText(el, label);
}
function metrics(container, items) {
  if (!container.childElementCount) {
    for (const _ of items) {
      const part = document.createElement("div");
      part.className = "metric";
      part.append(document.createElement("span"), document.createElement("b"));
      container.append(part);
    }
  }
  items.forEach(([label, value], i) => {
    setText(container.children[i].firstChild, label);
    setText(container.children[i].lastChild, String(value));
  });
}
function createPanels() {
  $("host").textContent = location.host;
  for (let id = 1; id <= 4; id++) {
    const button = document.createElement("button");
    button.className = "slot";
    button.innerHTML = `<span class="line"><span class="identity"><i data-icon="chip"></i>Rx${id}</span>
      <span class="indicator"></span></span><span class="line"><span class="port"></span>
      <span class="level"><i data-icon="bars"></i><span></span></span></span>`;
    button.onclick = () => {
      selected = id;
      lastView = null;
      message("error");
      render();
    };
    $("slots").append(button);

    const link = document.createElement("div");
    link.className = "link-row";
    link.innerHTML = `<b>Rx${id}</b><select aria-label="Cổng Rx${id}"></select><button></button><small></small>`;
    link.querySelector("button").onclick = () => {
      const row = state.receivers[id-1];
      if (row.state === "offline") command(id, "connect", {port: link.querySelector("select").value});
      else command(id, "disconnect");
    };
    $("links").append(link);

    const node = document.createElement("article");
    node.className = "panel plot node";
    node.innerHTML = `<div class="line"><span class="identity"><i data-icon="chip"></i>Rx${id}</span>
      <span class="indicator"></span></div><h3></h3><p></p>
      <div class="graph"><canvas aria-label="Điểm chuyển động Rx${id}"></canvas></div>
      <div class="metrics"></div><button>Thử riêng Rx${id}</button>`;
    node.querySelector("button").onclick = () => {
      selected = id;
      location.hash = "single";
    };
    $("combined-rows").append(node);
  }
  for (const el of document.querySelectorAll("[data-icon]")) {
    el.innerHTML = `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[el.dataset.icon]}"/></svg>`;
  }
  for (let n = 1; n <= 13; n++) $("channel").add(new Option(String(n), n));
}

function renderSlots() {
  for (const row of state.receivers) {
    const button = $("slots").children[row.id-1];
    button.setAttribute("aria-pressed", row.id === selected);
    indicator(button.querySelector(".indicator"), labels[row.state], online(row) ? "on" : "");
    setText(button.querySelector(".port"), row.port || "Chưa gán cổng");
    setText(button.querySelector(".level span"), display(row.rssi ?? row.compact.rssi, " dBm"));
  }
}

function renderLinks() {
  if (!$("connections").open || !state) return;
  const bus = state.transport === "rs485";
  let help = "Mỗi cổng chỉ gán cho một Rx. Đóng Tkinter hoặc Serial Monitor nếu cổng đang bận.";
  if (bus) help = "Các Rx dùng chung cổng RS485 do máy chủ quản lý.";
  else if (!state.ports.length) help = "Chưa thấy cổng COM. Cắm ESP32 vào USB-UART, danh sách sẽ tự cập nhật.";
  setText($("ports-help"), help);
  const used = state.receivers.filter(row => row.state !== "offline").map(row => row.port);
  for (const row of state.receivers) {
    const link = $("links").children[row.id-1];
    const input = link.querySelector("select");
    const button = link.querySelector("button");
    const claimed = row.state !== "offline";
    const choices = bus || claimed ? [row.port || state.ports[0]] : state.ports.filter(port => !used.includes(port));
    const key = JSON.stringify(choices);
    if (input.dataset.key !== key) {
      const choice = input.value;
      input.dataset.key = key;
      input.replaceChildren(...choices.map(port => new Option(port, port)));
      if (!choices.length) input.add(new Option("Chưa có cổng trống", ""));
      if (choices.includes(choice)) input.value = choice;
    }
    input.disabled = bus || claimed || !choices.length;
    button.disabled = busy || !healthy || bus || (!claimed && !input.value);
    setText(button, claimed ? "Ngắt kết nối" : "Kết nối");
    setText(link.querySelector("small"), row.message || labels[row.state]);
  }
}

function renderSource(row, changed) {
  const canWatch = ["idle", "live"].includes(row.state);
  const networks = row.routers;
  const key = JSON.stringify([row.id, networks, row.mac, row.channel]);
  if ($("router").dataset.key !== key || changed) {
    $("router").dataset.key = key;
    $("router").replaceChildren(new Option("Nhập BSSID thủ công", ""));
    for (const ap of networks) {
      const title = `${ap.ssid || "Ẩn SSID"} · ${ap.mac} · Kênh ${ap.channel} · ${ap.rssi} dBm`;
      $("router").add(new Option(title, ap.mac));
    }
    const draft = drafts.get(row.id);
    const mac = draft?.mac ?? row.mac ?? "";
    $("mac").value = mac;
    $("channel").value = draft?.channel ?? row.channel ?? 1;
    $("router").value = networks.some(ap => ap.mac === mac) ? mac : "";
  }
  const active = row.state === "live";
  const matches = active && row.mac === $("mac").value.trim().toLowerCase().replaceAll("-", ":")
                        && row.channel === Number($("channel").value);
  for (const id of ["router", "mac", "channel", "scan", "watch"]) {
    $(id).disabled = !healthy || busy || !canWatch;
  }
  $("watch").disabled ||= matches;
  setText($("watch").querySelector("span"), active ? (matches ? "Đang thu" : "Đổi nguồn") : "Bắt đầu thu");
  $("stop").hidden = !active;
  $("stop").disabled = !healthy || busy;
  const hints = {
    offline: "Chọn Kết nối để gán cổng USB của ESP32.",
    connecting: "Đang xác nhận firmware trên cổng USB…",
    scanning: "Đang quét thụ động các kênh 2,4 GHz…",
    starting: "Chờ ESP32 xác nhận BSSID và kênh…",
    status: "MCU đã gửi gói trạng thái. Xem kết quả trong mục Trạng thái Rx.",
    idle: networks.length ? `Tìm thấy ${networks.length} router. Chọn nguồn rồi bắt đầu thu.`
                          : "Quét router hoặc nhập BSSID và kênh để thu thụ động.",
    live: `${row.mac}  ·  Kênh ${row.channel}  ·  ${row.rf_age == null ? "Chờ khung Wi-Fi" : "Khung cuối · " + age(row.rf_age)}`,
  };
  if (row.state === "idle" && row.scan_complete && !networks.length) {
    hints.idle = "Lần quét vừa rồi tìm thấy 0 router. Thử quét lại hoặc nhập BSSID thủ công.";
  }
  setText($("target"), `Rx${row.id}  /  ${hints[row.state]}`);
}

function renderSignals(row) {
  const values = row.history.map(pair => pair[1]);
  const haveRF = values.length > 0;
  const live = row.state === "live";
  setText($("rssi"), display(row.rssi));
  setText($("samples"), live ? String(row.csi_count) : dash);
  setText($("last-csi"), row.csi_count ? age(row.csi_age) : "");
  plot($("rf-chart"), row.history, "rssi", live ? "Chờ khung Wi-Fi" : "Chưa thu tín hiệu");
  const bins = row.bins.map((amp, i) => [i + row.first_bin, amp]);
  plot($("csi-chart"), bins, "csi", live ? "Chờ gói có CSI" : "Chưa thu CSI");
  metrics($("rf-metrics"), [
    ["Thấp nhất", haveRF ? display(Math.min(...values), " dBm") : dash],
    ["Trung bình", haveRF ? display(values.reduce((a,b) => a+b, 0)/values.length, " dBm", 1) : dash],
    ["Cao nhất", haveRF ? display(Math.max(...values), " dBm") : dash],
  ]);
  metrics($("csi-metrics"), [
    ["Bin LLTF", bins.length || dash],
    ["Biên độ đỉnh", bins.length ? display(Math.max(...row.bins), "", 1) : dash],
    ["Tốc độ · 3 s", live ? display(row.csi_rate, " mẫu/s", 1) : dash],
  ]);
  metrics($("frames"), [
    ["Khung quản lý", live ? row.mgmt : dash],
    ["Khung dữ liệu", live ? row.data : dash],
    ["Kênh Wi-Fi", row.channel ?? dash],
    ["Rx kết nối", `${state.receivers.filter(online).length} / 4`],
  ]);
}

function decisionText(model, operation) {
  if (model.occupied === true) return operation ? "Có người" : "Đã phát hiện chuyển động";
  if (model.occupied === false) return operation ? "Không có người" : "Chưa phát hiện chuyển động";
  if (operation && model.state === "waiting") return model.age_s == null ? "Chờ gói MCU" : "MCU chưa có CSI";
  return stages[model.state] || "Chưa đủ dữ liệu";
}

function renderSingle(row, changed) {
  const d = row.detector;
  const live = row.state === "live";
  setText($("single-name"), `Rx${row.id} · ${row.port || labels[row.state]}`);
  setText($("single-result"), live ? decisionText(d, false) : "Chưa thu CSI");
  const hints = {
    uncalibrated: "Giữ phòng trống rồi nhấn Đo nền. Hệ thống cần 30 mẫu CSI để hiệu chuẩn.",
    calibrating: `Đang đo nền · ${d.progress}/${d.required} mẫu CSI. Giữ phòng trống.`,
    waiting: "Đã đo nền. Đang chờ ít nhất 5 mẫu CSI mới trong 3 giây.",
    ready: "Thử đi qua vùng thu và quan sát điểm chuyển động so với ngưỡng.",
    stale: "Đã quá 3 giây chưa có CSI hợp lệ. Kiểm tra nguồn phát và kênh Wi-Fi.",
  };
  setText($("guidance"), live ? hints[d.state] : "Chọn nguồn Wi-Fi trong Giám sát MCU và bắt đầu thu trên Rx này.");
  $("progress").value = d.progress;
  $("progress").max = d.required;
  $("calibrate").disabled = !healthy || busy || !live || d.state === "calibrating";
  $("reset").disabled = !healthy || busy || !live || d.state === "uncalibrated";
  $("save").disabled = !healthy || busy || !live;
  if (changed || $("threshold").dataset.rx !== String(row.id)
      || $("threshold").dataset.saved !== String(d.threshold)) {
    $("threshold").dataset.rx = row.id;
    $("threshold").dataset.saved = d.threshold;
    $("threshold").value = d.threshold;
  }
  setText($("threshold-note"), `Điểm đo mức thay đổi biên độ CSI so với nền. Cần đạt ngưỡng trong ${state.persistence} giây để xác nhận. Ngưỡng thử được lưu trong phiên này.`);
  setText($("score"), display(d.score, "", 3));
  setText($("limit"), `Ngưỡng ${d.threshold.toFixed(2)}`);
  plot($("score-chart"), d.history, "score", "Chờ điểm chuyển động", d.threshold);
}

function renderCombined(operation) {
  const system = state.system;
  setText($("decision-title"), operation ? "Trạng thái phòng từ MCU" : "Kiểm thử đồng thời 4 Rx");
  setText($("decision"), decisionText(system, operation));
  setText($("valid"), `${system.ready}/4 Rx có kết quả`);
  const active = system.active.map(id => `Rx${id}`).join(", ");
  let reason = active ? `Phát hiện tại ${active}.` : "Cần kết quả của cả bốn Rx để xác nhận vùng thu yên tĩnh.";
  if (system.ready === 4 && !active) reason = "Cả bốn Rx đều chưa phát hiện chuyển động.";
  if (operation && system.ready === 0) {
    reason = "Đang chờ gói trạng thái mới từ MCU.";
    if (state.receivers.some(row => ["live", "idle"].includes(row.state))) {
      reason += " Firmware đo CSI qua USB chỉ gửi dữ liệu đo.";
    }
  }
  if (!operation && state.transport === "rs485") reason = "Bus RS485 gửi gói đã xử lý. Xem Trạng thái Rx.";
  setText($("reason"), reason);
  $("calibrate-all").hidden = operation;
  $("calibrate-all").disabled = !healthy || busy || !state.receivers.some(row => row.state === "live")
    || state.receivers.some(row => row.detector?.state === "calibrating");
  for (const row of state.receivers) {
    const node = $("combined-rows").children[row.id - 1];
    const data = operation ? row.compact : row.detector;
    const ready = data.state === "ready";
    indicator(node.querySelector(".indicator"), labels[row.state], online(row) ? "on" : "");
    const title = node.querySelector("h3");
    title.classList.toggle("positive", data.occupied === true);
    setText(title, online(row) ? decisionText(data, operation) : "Chưa kết nối");
    let detail = row.message || row.port || "Chưa gán cổng";
    if (operation) detail += " · " + (data.age_s == null ? "Chưa có gói" : age(data.age_s));
    else if (row.state === "live") {
      detail += ` · ${row.csi_count} mẫu CSI · ${age(row.csi_age)}`;
      if (data.state === "calibrating") detail += ` · Nền ${data.progress}/${data.required}`;
    }
    setText(node.querySelector("p"), detail);
    node.querySelector(".graph").hidden = operation;
    node.querySelector("button").hidden = operation;
    node.querySelector(".metrics").hidden = !operation;
    if (operation) {
      metrics(node.querySelector(".metrics"), [
        ["RSSI", display(data.rssi, " dBm")], ["SNR", display(data.snr_db, " dB", 1)],
        ["PRR", data.prr == null ? dash : display(data.prr*100, "%", 1)],
      ]);
    } else {
      plot(node.querySelector("canvas"), data.history, "score", "Chờ điểm chuyển động", data.threshold);
      setText(node.querySelector("button"), ready ? `Điểm ${data.score.toFixed(3)} · Chi tiết` : `Thử riêng Rx${row.id}`);
    }
  }
}

function render() {
  if (!state) return;
  const row = state.receivers[selected-1];
  const view = `${page}/${selected}/${row.port}`;
  const changed = view !== lastView;
  lastView = view;
  $("transport").classList.toggle("demo", state.transport === "simulate");
  setText($("transport"), transportNames[state.transport]);
  if (page === "single" || page === "mcu") {
    renderSlots();
    message("receiver-note", row.message);
    if (page === "single") renderSingle(row, changed);
    else {
      renderSource(row, changed);
      renderSignals(row);
    }
  } else renderCombined(page === "operation");
  renderLinks();
}

async function request(path, options = {}) {
  const response = await fetch(path, {...options, signal: AbortSignal.timeout(4000)});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Máy chủ từ chối yêu cầu.");
  return data;
}

async function poll() {
  clearTimeout(timer);
  const version = ++generation;
  try {
    const data = await request(page === "operation" ? "/api/status" : "/api/state");
    if (version !== generation) return;
    state = data;
    healthy = true;
    indicator($("server"), "Máy chủ cục bộ", "on");
    setText($("updated"), "Cập nhật " + new Date().toLocaleTimeString("vi-VN"));
  } catch {
    if (version !== generation) return;
    healthy = false;
    indicator($("server"), "Mất kết nối", "bad");
    message("error", "Mất kết nối máy chủ. Đang thử lại, các số đo trên màn hình là dữ liệu cũ.");
  }
  if (healthy && $("error").textContent.startsWith("Mất kết nối máy chủ")) message("error");
  timer = setTimeout(poll, healthy ? (page === "operation" ? 800 : 300) : 1500);
  render();
}

async function command(rx, action, args = {}) {
  if (busy || !healthy) return;
  busy = true;
  message("error");
  message("link-error");
  render();
  try {
    const ids = Array.isArray(rx) ? rx : [rx];
    const results = await Promise.allSettled(ids.map(id => request("/api/command", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({rx:id, action, ...args}),
    })));
    const failures = results.flatMap((result,i) => result.status === "rejected" ?
      [`Rx${ids[i]} · ${result.reason.message}`] : []);
    if (failures.length) message($("connections").open ? "link-error" : "error", failures.join("  "));
    else if (action === "watch" || action === "disconnect") drafts.delete(rx);
  } finally {
    busy = false;
    await poll();
  }
}

function navigate() {
  const name = location.hash.slice(1);
  page = Object.hasOwn(pages, name) ? name : "mcu";
  for (const link of document.querySelectorAll("nav a")) {
    const active = link.dataset.page === page;
    link.classList.toggle("selected", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  setText($("heading"), pages[page]);
  document.title = pages[page] + " · ISAC Monitor";
  $("selection").hidden = !["mcu", "single"].includes(page);
  $("mcu").hidden = page !== "mcu";
  $("single").hidden = page !== "single";
  $("combined").hidden = !$("selection").hidden;
  state = lastView = null;
  message("error");
  poll();
}
function rememberSource() {
  drafts.set(selected, {mac: $("mac").value, channel: $("channel").value});
  if (state) renderSource(state.receivers[selected-1], false);
}
$("router").onchange = () => {
  const ap = state.receivers[selected-1].routers.find(item => item.mac === $("router").value);
  $("mac").value = ap?.mac ?? "";
  $("channel").value = ap?.channel ?? 1;
  rememberSource();
};
$("mac").oninput = $("channel").onchange = () => {
  $("router").value = "";
  rememberSource();
};
$("scan").onclick = () => command(selected, "scan");
$("source").onsubmit = event => {
  event.preventDefault();
  command(selected, "watch", {mac: $("mac").value, channel: Number($("channel").value)});
};
$("stop").onclick = () => command(selected, "stop");
$("calibrate").onclick = () => command(selected, "calibrate");
$("reset").onclick = () => command(selected, "reset");
$("settings").onsubmit = event => {
  event.preventDefault();
  command(selected, "threshold", {value: Number($("threshold").value)});
};
$("calibrate-all").onclick = () => {
  const ids = state.receivers.filter(row => row.state === "live").map(row => row.id);
  command(ids, "calibrate");
};
$("connect").onclick = () => {
  message("link-error");
  $("connections").showModal();
  renderLinks();
};
$("close").onclick = () => $("connections").close();
window.addEventListener("hashchange", navigate);
window.addEventListener("resize", render);
createPanels();
navigate();
