const byId = (id) => document.getElementById(id);

function formatRaw(value) {
  if (value === undefined || value === null || value === "") return "—";
  const number = Number(value);
  if (!Number.isFinite(number)) return String(value);
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(number);
}

function setProviderState(kind, message) {
  const node = byId("provider-status");
  node.className = "provider-pill " + kind;
  node.textContent = message;
}

async function loadStatus() {
  const response = await fetch("/v1/system/status", { cache: "no-store" });
  if (!response.ok) throw new Error("System status endpoint returned " + response.status);
  const data = await response.json();
  byId("system-mode").textContent = data.live_execution_enabled ? "LIVE" : "READ-ONLY";
}

async function loadPools() {
  const response = await fetch("/v1/thorchain/pools?status=available", { cache: "no-store" });
  if (!response.ok) throw new Error("Midgard returned HTTP " + response.status);
  const result = await response.json();
  const rows = byId("pool-table");
  rows.replaceChildren();
  byId("pool-count").textContent = formatRaw(result.count);
  byId("pool-updated").textContent = "Получено: " + new Date().toLocaleTimeString();
  for (const pool of result.data) {
    const row = document.createElement("tr");
    const values = [
      ["asset-name", pool.asset || "Неизвестный актив"],
      ["", pool.status || "—"],
      ["", formatRaw(pool.assetDepth)],
      ["", formatRaw(pool.runeDepth)],
      ["", formatRaw(pool.volume24h)]
    ];
    values.forEach(([className, value], index) => {
      const cell = document.createElement("td");
      if (className) cell.className = className;
      if (index === 1) {
        const badge = document.createElement("span");
        badge.className = "pool-state" + (pool.status === "Available" ? "" : " other");
        badge.textContent = value;
        cell.append(badge);
      } else {
        cell.textContent = value;
      }
      row.append(cell);
    });
    rows.append(row);
  }
  if (!result.data.length) {
    rows.innerHTML = '<tr><td colspan="5" class="empty-state">Пулы не найдены для выбранного фильтра.</td></tr>';
  }
  setProviderState("ok", "MIDGARD: ДОСТУПЕН");
}

async function refreshDashboard() {
  const button = byId("refresh-button");
  const error = byId("pool-error");
  button.disabled = true;
  error.hidden = true;
  try {
    await loadStatus();
    await loadPools();
    byId("health-line").innerHTML = '<span class="status-dot"></span><span>API отвечает; данные THORChain получены</span>';
    byId("last-refresh").textContent = "Последнее обновление: " + new Date().toLocaleString();
  } catch (problem) {
    setProviderState("error", "ИСТОЧНИК НЕДОСТУПЕН");
    byId("health-line").innerHTML = '<span class="status-dot amber"></span><span>Ошибка получения данных</span>';
    error.textContent = problem instanceof Error ? problem.message : "Неизвестная ошибка";
    error.hidden = false;
  } finally {
    button.disabled = false;
  }
}

byId("refresh-button").addEventListener("click", refreshDashboard);
refreshDashboard();
