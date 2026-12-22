const byId = (id) => document.getElementById(id);

// Administrative token is intentionally memory-only: never persist secrets in browser storage.
let riskAdminToken = "";

async function loadRiskAudit() {
  const tokenInput = byId("risk-admin-token");
  const token = tokenInput.value.trim() || riskAdminToken;
  const status = byId("risk-audit-status");
  const error = byId("risk-audit-error");
  const button = byId("risk-audit-load");
  error.hidden = true;
  if (!token) {
    status.className = "provider-pill pending";
    status.textContent = "ТРЕБУЕТСЯ ДОСТУП";
    error.textContent = "Введите административный токен.";
    error.hidden = false;
    return;
  }
  riskAdminToken = token;
  button.disabled = true;
  status.className = "provider-pill pending";
  status.textContent = "ЗАГРУЗКА";
  try {
    const response = await fetch("/v1/admin/risk/events?limit=100", {
      cache: "no-store",
      headers: { Authorization: "Bearer " + riskAdminToken },
    });
    if (response.status === 401) {
      riskAdminToken = "";
      tokenInput.value = "";
      throw new Error("Доступ отклонён. Проверьте ADMIN_API_TOKEN; токен очищен из памяти.");
    }
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || "Risk audit API returned " + response.status);
    }
    const data = await response.json();
    if (data.source !== "internal_risk_audit_events" || !Array.isArray(data.events)) {
      throw new Error("Неизвестный формат ответа журнала.");
    }
    const rows = byId("risk-audit-table");
    rows.replaceChildren();
    for (const event of data.events) {
      const row = document.createElement("tr");
      const time = document.createElement("td");
      const state = document.createElement("td");
      const profile = document.createElement("td");
      const key = document.createElement("td");
      const details = document.createElement("td");
      time.textContent = event.created_at
        ? new Date(event.created_at).toLocaleString(undefined, { timeZone: "UTC" }) + " UTC"
        : "—";
      state.textContent = String(event.state || "UNKNOWN");
      state.className = "risk-state-" + String(event.state || "unknown").toLowerCase();
      profile.textContent = event.profile_version || "—";
      key.textContent = event.event_key || "—";
      const detailText = JSON.stringify(event.payload ?? {});
      details.textContent = detailText.length > 420 ? detailText.slice(0, 417) + "…" : detailText;
      details.title = detailText;
      row.append(time, state, profile, key, details);
      rows.appendChild(row);
    }
    if (!data.events.length) {
      const row = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = 5;
      cell.className = "empty-state";
      cell.textContent = "Сохранённых риск-событий пока нет. Это не подтверждает отсутствие риска.";
      row.appendChild(cell);
      rows.appendChild(row);
    }
    byId("risk-audit-count").textContent = String(data.count ?? data.events.length);
    byId("risk-audit-latest").textContent = data.events[0]?.state || "—";
    byId("risk-audit-source").textContent = data.source;
    byId("risk-audit-message").textContent = data.notice || "Журнал загружен. Только просмотр.";
    status.className = "provider-pill ok";
    status.textContent = "ДОСТУП ПОДТВЕРЖДЁН";
  } catch (problem) {
    status.className = "provider-pill error";
    status.textContent = "ЖУРНАЛ НЕДОСТУПЕН";
    error.textContent = problem instanceof Error ? problem.message : String(problem);
    error.hidden = false;
  } finally {
    button.disabled = false;
  }
}




async function loadPaperPortfolios() {
  const status = byId("paper-portfolios-status");
  const error = byId("paper-portfolios-error");
  const button = byId("paper-portfolios-load");
  error.hidden = true;
  if (!riskAdminToken) {
    status.textContent = "Сначала введите токен и загрузите журнал в разделе «Защита капитала». Токен хранится только в памяти вкладки.";
    return;
  }
  button.disabled = true;
  status.textContent = "Загрузка виртуальных портфелей…";
  try {
    const response = await fetch("/v1/admin/paper/portfolios?limit=100", {
      cache: "no-store",
      headers: { Authorization: "Bearer " + riskAdminToken },
    });
    if (response.status === 401) {
      riskAdminToken = "";
      byId("risk-admin-token").value = "";
      throw new Error("Доступ отклонён. Токен очищен из памяти.");
    }
    if (!response.ok) throw new Error("Paper portfolio API returned " + response.status);
    const data = await response.json();
    if (data.source !== "internal_paper_portfolios" || !Array.isArray(data.portfolios)) {
      throw new Error("Неизвестный формат ответа виртуальных портфелей.");
    }
    const body = byId("paper-portfolios-table");
    body.replaceChildren();
    for (const portfolio of data.portfolios) {
      const row = document.createElement("tr");
      for (const value of [
        portfolio.strategy_id, portfolio.base_currency, portfolio.initial_cash,
        portfolio.cash_balance, portfolio.status
      ]) {
        const cell = document.createElement("td");
        cell.textContent = value == null ? "—" : String(value);
        row.appendChild(cell);
      }
      const actionCell = document.createElement("td");
      const detailButton = document.createElement("button");
      detailButton.type = "button";
      detailButton.className = "secondary-button";
      detailButton.textContent = "Позиции и история";
      detailButton.addEventListener("click", () => loadPaperPortfolioDetail(String(portfolio.strategy_id)));
      actionCell.appendChild(detailButton);
      row.appendChild(actionCell);
      body.appendChild(row);
    }
    if (!data.portfolios.length) {
      const row = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = 6;
      cell.className = "empty-state";
      cell.textContent = "Виртуальные портфели ещё не созданы.";
      row.appendChild(cell);
      body.appendChild(row);
    }
    status.textContent = data.notice || "Виртуальные портфели загружены.";
  } catch (problem) {
    error.textContent = problem instanceof Error ? problem.message : String(problem);
    error.hidden = false;
    status.textContent = "Не удалось загрузить виртуальные портфели.";
  } finally {
    button.disabled = false;
  }
}

async function loadPaperPortfolioDetail(strategyId) {
  const panel = byId("paper-portfolio-detail");
  const error = byId("paper-portfolios-error");
  error.hidden = true;
  panel.hidden = false;
  panel.textContent = "Загрузка истории…";
  try {
    const response = await fetch("/v1/admin/paper/portfolios/" + encodeURIComponent(strategyId) + "?event_limit=100", {
      cache: "no-store",
      headers: { Authorization: "Bearer " + riskAdminToken },
    });
    if (response.status === 401) {
      riskAdminToken = "";
      byId("risk-admin-token").value = "";
      throw new Error("Доступ отклонён. Токен очищен из памяти.");
    }
    if (!response.ok) throw new Error("Paper portfolio detail API returned " + response.status);
    const data = await response.json();
    if (data.source !== "internal_paper_ledger" || !data.portfolio) {
      throw new Error("Неизвестный формат истории виртуального портфеля.");
    }
    const portfolio = data.portfolio;
    const heading = document.createElement("h3");
    heading.textContent = "Позиции · " + portfolio.strategy_id;
    const positions = document.createElement("table");
    positions.innerHTML = "<thead><tr><th>АКТИВ</th><th>КОЛИЧЕСТВО</th><th>СРЕДНЯЯ СЕБЕСТОИМОСТЬ</th><th>СЕБЕСТОИМОСТЬ</th></tr></thead>";
    const positionBody = document.createElement("tbody");
    for (const position of (portfolio.positions || [])) {
      const row = document.createElement("tr");
      for (const value of [position.asset, position.quantity, position.average_cost, position.cost_basis]) {
        const cell = document.createElement("td");
        cell.textContent = value == null ? "—" : String(value);
        row.appendChild(cell);
      }
      positionBody.appendChild(row);
    }
    positions.appendChild(positionBody);
    const eventsHeading = document.createElement("h3");
    eventsHeading.textContent = "Последние операции";
    const events = document.createElement("table");
    events.innerHTML = "<thead><tr><th>КЛЮЧ</th><th>ТИП</th><th>КОМИССИЯ</th><th>ИЗМЕНЕНИЕ ДЕНЕГ</th><th>РЕАЛИЗОВАННЫЙ PnL</th><th>RISK EVENT</th></tr></thead>";
    const eventBody = document.createElement("tbody");
    for (const event of (portfolio.events || [])) {
      const row = document.createElement("tr");
      for (const value of [event.event_key, event.event_type, event.fee, event.cash_delta, event.realized_pnl, event.risk_event_key]) {
        const cell = document.createElement("td");
        cell.textContent = value == null ? "—" : String(value);
        row.appendChild(cell);
      }
      eventBody.appendChild(row);
    }
    events.appendChild(eventBody);

    const equitySection = document.createElement("section");
    equitySection.className = "paper-equity-history";
    const equityHeading = document.createElement("h3");
    equityHeading.textContent = "Кривая капитала и просадка";
    equitySection.appendChild(equityHeading);
    const equityNote = document.createElement("p");
    equityNote.className = "table-note";
    equityNote.textContent = "Загрузка неизменяемых снимков оценки…";
    equitySection.appendChild(equityNote);
    const equityResponse = await fetch(
      "/v1/admin/paper/portfolios/" + encodeURIComponent(strategyId) + "/equity?limit=500",
      { cache: "no-store", headers: { Authorization: "Bearer " + riskAdminToken } }
    );
    if (equityResponse.status === 401) {
      riskAdminToken = "";
      byId("risk-admin-token").value = "";
      throw new Error("Доступ отклонён. Токен очищен из памяти.");
    }
    if (!equityResponse.ok) throw new Error("Paper equity history API returned " + equityResponse.status);
    const equityData = await equityResponse.json();
    if (equityData.source !== "internal_paper_equity_snapshots" ||
        !equityData.history || !Array.isArray(equityData.history.points)) {
      throw new Error("Неизвестный формат истории стоимости виртуального портфеля.");
    }
    const history = equityData.history;
    const points = history.points.map((point) => ({
      observedAt: point.observed_at,
      equity: Number(point.equity_usd),
      drawdown: Number(point.drawdown_pct),
    })).filter((point) => Number.isFinite(point.equity) && point.equity >= 0);
    if (!points.length) {
      equityNote.textContent = "Снимков пока нет. Сборщик переоценки ещё не запущен или не сохранил полную свежую оценку.";
    } else {
      const values = points.map((point) => point.equity);
      const minValue = Math.min(...values);
      const maxValue = Math.max(...values);
      const range = maxValue - minValue || Math.max(maxValue * 0.01, 1);
      const coords = points.map((point, index) => {
        const x = points.length === 1 ? 320 : 24 + index * 592 / (points.length - 1);
        const y = 150 - ((point.equity - minValue) / range) * 126;
        return x.toFixed(2) + "," + y.toFixed(2);
      });
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("viewBox", "0 0 640 180");
      svg.setAttribute("role", "img");
      svg.setAttribute("aria-label", "История стоимости виртуального портфеля в долларах США");
      svg.setAttribute("width", "100%");
      svg.setAttribute("height", "180");
      const line = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
      line.setAttribute("points", coords.join(" "));
      line.setAttribute("fill", "none");
      line.setAttribute("stroke", "currentColor");
      line.setAttribute("stroke-width", "3");
      line.setAttribute("stroke-linecap", "round");
      line.setAttribute("stroke-linejoin", "round");
      svg.appendChild(line);
      if (points.length === 1) {
        const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        dot.setAttribute("cx", "320");
        dot.setAttribute("cy", "150");
        dot.setAttribute("r", "5");
        dot.setAttribute("fill", "currentColor");
        svg.appendChild(dot);
      }
      equitySection.appendChild(svg);
      const lastPoint = points[points.length - 1];
      const lastDate = lastPoint.observedAt ? new Date(lastPoint.observedAt) : null;
      const dateLabel = lastDate && Number.isFinite(lastDate.getTime())
        ? lastDate.toLocaleString() : "время неизвестно";
      equityNote.textContent = "Снимков: " + points.length +
        " · Максимальная просадка: " + (Number.isFinite(Number(history.max_drawdown_pct))
          ? Number(history.max_drawdown_pct).toFixed(2) + "%" : "—") +
        " · Последняя оценка: " + dateLabel +
        " · Текущая стоимость: $" + lastPoint.equity.toFixed(2);
    }
    panel.replaceChildren(heading, positions, equitySection, eventsHeading, events);
  } catch (problem) {
    panel.replaceChildren();
    error.textContent = problem instanceof Error ? problem.message : String(problem);
    error.hidden = false;
  }
}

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
  const newsState = data.news_collector?.status || "unknown";
  const newsPill = byId("news-panel-status");
  newsPill.className = "provider-pill " + (newsState === "healthy" ? "ok" : "pending");
  newsPill.textContent = "СБОРЩИК: " + newsState.toUpperCase();
  byId("news-card-status").textContent = "Сборщик: " + newsState;
}


async function loadProtection() {
  const response = await fetch("/v1/protection/inputs", { cache: "no-store" });
  if (!response.ok) throw new Error("Protection input endpoint returned " + response.status);
  const data = await response.json();
  const state = byId("protection-state");
  const summary = byId("protection-summary");
  const missing = byId("protection-missing");
  const metrics = byId("protection-metrics");
  const unhealthyCount = (data.unhealthy_inputs || []).length;
  state.className = "provider-pill " + (data.state === "ready_for_manual_review" ? "pending" : "error");
  state.textContent = data.state === "ready_for_manual_review"
    ? "ВХОДЫ ГОТОВЫ · НУЖНА ПРОВЕРКА"
    : "БЛОКИРОВКА · " + String(data.state).replaceAll("_", " ").toUpperCase();
  summary.textContent = "Неисправных/неизвестных источников: " + unhealthyCount
    + ". Недостающих групп показателей: " + (data.missing_inputs || []).length
    + ". Новые риски разрешены: нет. Исполнение: запрещено.";
  metrics.replaceChildren();
  const btc = data.inputs?.btc_realized_volatility_and_5m_move;
  const pool = data.inputs?.pool_liquidity_change;
  const oracle = data.inputs?.btc_pool_price_divergence;
  const stablecoins = data.inputs?.stablecoin_depeg;
  const incidents = data.inputs?.protocol_incidents;
  const orderbook = data.inputs?.centralized_order_book_liquidity;
  const portfolio = data.inputs?.portfolio_exposure_and_nav;
  const metricLines = [];
  if (btc?.status === "healthy") {
    metricLines.push(
      "BTC · 5 мин: " + btc.five_minute_move_pct.toFixed(3) + "%; realized vol: "
      + btc.realized_volatility_5m_pct.toFixed(3) + "%"
    );
  } else {
    metricLines.push("BTC · 5 мин: пока нет надёжного окна (" + (btc?.reason || btc?.status || "нет данных") + ")");
  }
  if (pool?.status === "healthy") {
    metricLines.push(
      "THORChain · ликвидность " + pool.pool + ": "
      + (pool.change_pct >= 0 ? "+" : "") + pool.change_pct.toFixed(3) + "% за "
      + pool.elapsed_seconds + " сек."
    );
  } else {
    metricLines.push("THORChain · изменение ликвидности: пока нет двух свежих наблюдений");
  }
  if (oracle?.status === "healthy" || oracle?.status === "review_required") {
    metricLines.push(
      "BTC · расхождение цены пула с Binance: "
      + (oracle.divergence_pct >= 0 ? "+" : "") + oracle.divergence_pct.toFixed(3) + "%"
      + (oracle.status === "review_required" ? " · ПРОВЕРИТЬ" : "")
    );
  } else {
    metricLines.push("BTC · расхождение цены пула: нет свежей пары источников");
  }
  if (stablecoins?.status === "healthy" || stablecoins?.status === "review_required") {
    metricLines.push(
      "Стейблкоины · худшее отклонение: "
      + stablecoins.worst_absolute_depeg_pct.toFixed(3) + "%"
      + (stablecoins.status === "review_required" ? " · ПРОВЕРИТЬ" : "")
    );
  } else {
    metricLines.push("Стейблкоины · нет полного свежего набора котировок");
  }
  if (orderbook?.status === "review_required") {
    metricLines.push("Стакан BTCUSDT · резкое сокращение глубины относительно часовой медианы; новые риски заблокированы до проверки");
  } else if (orderbook?.status === "healthy") {
    metricLines.push(
      "Стакан BTCUSDT · spread: " + Number(orderbook.spread_bps).toFixed(2) + " bps; bid/ask depth ±0,5%: "
      + formatRaw(orderbook.bid_depth_0_5pct_quote) + " / " + formatRaw(orderbook.ask_depth_0_5pct_quote)
      + " " + String(orderbook.quote_currency || "quote asset") + "; imbalance: " + (Number(orderbook.depth_imbalance_0_5pct) * 100).toFixed(1) + "%"
      + "; модель продажи 10k " + String(orderbook.quote_currency || "quote") + ": " + Number(orderbook.simulated_10k_sell_slippage_pct).toFixed(3) + "%"
    );
  } else if (orderbook?.status === "warming_up") {
    metricLines.push("Стакан BTCUSDT · поток синхронизирован, но часовая история глубины ещё не набрана; защита ликвидности пока неполная");
  } else {
    metricLines.push("Стакан BTCUSDT · синхронизированная книга неизвестна/устарела; риск выхода не подтверждён");
  }
  if (portfolio?.status === "healthy") {
    metricLines.push("Портфель · оценка полной экспозиции доступна (финансовые детали скрыты)");
  } else {
    metricLines.push("Портфель · NAV не рассчитан: нет полного свежего набора котировок/настроек");
  }
  if (incidents?.status === "review_required") {
    metricLines.push(
      "Инциденты · требуют проверки: " + incidents.incident_count
    );
  } else if (incidents?.status === "healthy") {
    metricLines.push("Инциденты · высокоприоритетных сообщений не найдено в отслеживаемых лентах");
  } else {
    metricLines.push("Инциденты · мониторинг новостей недоступен или устарел");
  }
  for (const line of metricLines) {
    const row = document.createElement("p");
    row.textContent = line;
    metrics.appendChild(row);
  }
  missing.replaceChildren();
  for (const item of (data.missing_inputs || [])) {
    const row = document.createElement("li");
    row.textContent = item.replaceAll("_", " ");
    missing.appendChild(row);
  }
}

async function loadBTC() {
  const response = await fetch("/v1/market/btc/candles?interval=1d&limit=90", { cache: "no-store" });
  if (!response.ok) throw new Error("BTC market-data endpoint returned " + response.status);
  const result = await response.json();
  if (!result.data.length) throw new Error("BTC history is currently empty");
  const candles = result.data;
  const latest = Number(candles[candles.length - 1].close);
  const previous = candles.length > 1 ? Number(candles[candles.length - 2].close) : latest;
  const change = previous ? ((latest - previous) / previous) * 100 : 0;
  byId("btc-price").textContent = "$" + new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(latest);
  byId("btc-change").textContent = (change >= 0 ? "+" : "") + change.toFixed(2) + "% vs previous daily close";
  byId("btc-change").className = "metric-foot " + (change >= 0 ? "positive" : "negative");
  const status = byId("btc-source-status");
  status.className = "provider-pill " + (result.stale_fallback ? "pending" : "ok");
  status.textContent = result.stale_fallback ? "CACHED DATA" : "BINANCE: UPDATED";
  drawBTCChart(candles);
}

let marketSearchActive = false;

function formatMarketPrice(value) {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "currency", currency: "USD",
    minimumFractionDigits: number > 0 && number < 1 ? 4 : 2,
    maximumFractionDigits: number > 0 && number < 1 ? 8 : 2
  }).format(number);
}

function formatMarketPercent(value) {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return (number > 0 ? "+" : "") + number.toFixed(2) + "%";
}

function renderMarketAssets(rows) {
  const table = byId("market-assets-table");
  table.replaceChildren();
  if (!rows.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 13;
    cell.className = "empty-state";
    cell.textContent = "Совпадений не найдено. Проверьте название или тикер.";
    row.append(cell);
    table.append(row);
    return;
  }
  for (const asset of rows) {
    const row = document.createElement("tr");
    const values = [
      asset.market_cap_rank ?? "—",
      (asset.name || asset.id) + " (" + String(asset.symbol || "").toUpperCase() + ")",
      formatMarketPrice(asset.current_price),
      formatMarketPercent(asset.price_change_percentage_1h),
      formatMarketPercent(asset.price_change_percentage_24h),
      formatMarketPercent(asset.price_change_percentage_7d),
      formatRaw(asset.market_cap),
      formatRaw(asset.total_volume),
      asset.chain_id || "—",
      asset.dex_id || "—",
      asset.token_address || "—",
      formatRaw(asset.liquidity_usd),
      asset.pair_url || ""
    ];
    values.forEach((value, index) => {
      const cell = document.createElement("td");
      if (index === 12) {
        const markets = Array.isArray(asset.dex_pairs) && asset.dex_pairs.length
          ? asset.dex_pairs
          : (asset.pair_url ? [{ dex_id: asset.dex_id, pair_url: asset.pair_url }] : []);
        if (markets.length) {
          const list = document.createElement("div");
          list.className = "market-pair-links";
          for (const market of markets) {
            try {
              const pairUrl = new URL(String(market.pair_url || ""));
              if (pairUrl.protocol !== "https:" || pairUrl.hostname !== "dexscreener.com") continue;
              const link = document.createElement("a");
              link.href = pairUrl.href;
              link.target = "_blank";
              link.rel = "noopener noreferrer";
              link.textContent = (market.dex_id || "DEX") + " · открыть";
              list.append(link);
            } catch {
              // Ignore malformed upstream pair URLs.
            }
          }
          if (list.childElementCount) {
            cell.append(list);
            if (asset.dex_pair_count > 1) {
              const count = document.createElement("small");
              count.textContent = asset.dex_pair_count + " торговых пар";
              cell.append(count);
            }
            if (asset.cross_dex_price_spread_pct !== null
                && asset.cross_dex_price_spread_pct !== undefined
                && asset.cross_dex_quote_quality === "indicative") {
              const spread = document.createElement("small");
              spread.className = "market-cross-dex-spread";
              spread.textContent = "Разброс цен между DEX: "
                + formatMarketPercent(asset.cross_dex_price_spread_pct)
                + " (" + asset.cross_dex_venue_count + " площадки)";
              cell.append(spread);
            }
            if (asset.cross_dex_quote_quality === "stale_source") {
              const warning = document.createElement("small");
              warning.className = "market-data-warning";
              warning.textContent = "Сравнение цен скрыто: источник DEX вернул устаревшие данные.";
              cell.append(warning);
            }
          } else {
            cell.textContent = "—";
          }
        } else {
          cell.textContent = "—";
        }
      } else {
        cell.textContent = String(value);
        if (index === 11 && Array.isArray(asset.market_data_warnings)
            && asset.market_data_warnings.length) {
          const warning = document.createElement("small");
          warning.className = "market-data-warning";
          warning.textContent = asset.market_data_warnings.join(" ");
          cell.append(warning);
        }
      }
      if (index >= 3 && index <= 5) {
        const numeric = Number(index === 3 ? asset.price_change_percentage_1h
          : index === 4 ? asset.price_change_percentage_24h
          : asset.price_change_percentage_7d);
        if (Number.isFinite(numeric)) cell.className = numeric >= 0 ? "positive" : "negative";
      }
      if (index === 1) cell.className = "market-asset-name";
      row.append(cell);
    });
    table.append(row);
  }
}

function updateMarketAssetsStatus(result, label) {
  const status = byId("market-assets-status");
  const stale = Boolean(result.stale);
  status.className = "provider-pill " + (stale ? "pending" : "ok");
  const sourceLabel = result.sources ? "COINGECKO + DEX" : "COINGECKO";
  status.textContent = stale ? sourceLabel + " · УСТАРЕВШИЙ КЭШ" : sourceLabel + " · ОБНОВЛЕНО";
  const age = Number(result.age_seconds);
  const ageText = Number.isFinite(age) ? " · возраст кэша: " + age + " сек." : "";
  const sourceText = result.sources
    ? "CoinGecko: " + result.sources.coingecko + " · DEX Screener: " + result.sources.dex_screener
    : (result.source || "CoinGecko");
  const observed = typeof result.observed_at === "string" ? result.observed_at
    : result.observed_at && (result.observed_at.coingecko || result.observed_at.dex_screener);
  const timeText = observed ? " · получено " + new Date(observed).toLocaleString() : "";
  const errors = Array.isArray(result.source_errors) && result.source_errors.length
    ? " · Ошибки источников: " + result.source_errors.join(", ") : "";
  byId("market-assets-meta").textContent = label + " · " + sourceText + timeText + ageText + errors;
}

async function loadMarketAssets() {
  const response = await fetch("/v1/market/assets?per_page=100", { cache: "no-store" });
  if (!response.ok) throw new Error("Market catalogue returned HTTP " + response.status);
  const result = await response.json();
  renderMarketAssets(result.data || []);
  updateMarketAssetsStatus(result, "Топ-100 по капитализации · " + (result.count || 0) + " активов");
  byId("market-assets-error").hidden = true;
}

async function searchMarketAssets() {
  const query = byId("market-asset-query").value.trim();
  marketSearchActive = Boolean(query);
  if (!query) {
    byId("market-assets-error").textContent = "Введите название или тикер монеты.";
    byId("market-assets-error").hidden = false;
    return;
  }
  const button = byId("market-asset-search");
  button.disabled = true;
  byId("market-assets-error").hidden = true;
  try {
    const response = await fetch("/v1/market/search?q=" + encodeURIComponent(query) + "&limit=15", { cache: "no-store" });
    if (!response.ok) throw new Error("Coin search returned HTTP " + response.status);
    const result = await response.json();
    renderMarketAssets(result.data || []);
      const resultLabel = "Результаты: " + (result.coin_count || 0) + " каталогных активов · "
      + (result.dex_token_count || 0) + " DEX-токенов · "
      + (result.dex_pair_count || 0) + " торговых пар";
    updateMarketAssetsStatus(result, resultLabel);
  } catch (problem) {
    byId("market-assets-error").textContent = "Поиск временно недоступен: " + (problem instanceof Error ? problem.message : String(problem));
    byId("market-assets-error").hidden = false;
  } finally {
    button.disabled = false;
  }
}

function formatNewsTimestamp(item) {
  const value = item.published_at || item.fetched_at;
  const date = value ? new Date(value) : null;
  if (!date || Number.isNaN(date.getTime())) return "Дата публикации неизвестна";
  const formatted = date.toLocaleString();
  return item.timestamp_quality === "publisher_timestamp"
    ? formatted
    : "Публикация без даты · получено " + formatted;
}

async function loadNews() {
  const response = await fetch("/v1/news/latest?limit=40", { cache: "no-store" });
  if (!response.ok) throw new Error("News endpoint returned HTTP " + response.status);
  const result = await response.json();
  const host = byId("news-list");
  const error = byId("news-error");
  error.hidden = true;
  host.replaceChildren();
  byId("news-count").textContent = formatRaw(result.count);

  if (!result.data.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "Публикаций пока нет. Сборщик сохраняет новости после первого успешного цикла.";
    host.append(empty);
    return;
  }

  const severityLabels = {
    critical_review: "КРИТИЧЕСКИЙ ПРИОРИТЕТ · ПРОВЕРИТЬ",
    high_review: "ВЫСОКИЙ ПРИОРИТЕТ · ПРОВЕРИТЬ",
    monitor: "МОНИТОРИНГ",
    routine: "ОБЫЧНАЯ ПУБЛИКАЦИЯ"
  };

  for (const item of result.data) {
    const article = document.createElement("article");
    article.className = "news-item";
    const meta = document.createElement("div");
    meta.className = "news-meta";
    const severity = document.createElement("span");
    severity.className = "news-severity " + String(item.severity || "routine").replace(/[^a-z_]/g, "");
    severity.textContent = severityLabels[item.severity] || "НЕОЦЕНЕНО";
    const source = document.createElement("span");
    source.textContent = item.source_name + " · " + (item.trust_tier === "primary" ? "первичный источник" : "редакционное СМИ");
    const timestamp = document.createElement("span");
    timestamp.textContent = formatNewsTimestamp(item);
    meta.append(severity, source, timestamp);

    const title = document.createElement("a");
    title.className = "news-title";
    title.href = item.url;
    title.target = "_blank";
    title.rel = "noopener noreferrer";
    title.textContent = item.title;

    const summary = document.createElement("p");
    summary.className = "news-summary";
    summary.textContent = item.summary || "Краткое описание в RSS не предоставлено.";

    const footer = document.createElement("div");
    footer.className = "news-footer";
    const tags = document.createElement("span");
    tags.textContent = (item.tags || []).join(" · ");
    const score = document.createElement("span");
    score.textContent = "Эвристический балл: " + item.impact_score + "/100";
    footer.append(tags, score);

    article.append(meta, title, summary, footer);
    host.append(article);
  }
}

async function loadNewsSourceHealth() {
  const response = await fetch("/v1/news/sources?limit=100", { cache: "no-store" });
  if (!response.ok) throw new Error("News source health returned HTTP " + response.status);
  const result = await response.json();
  const host = byId("news-source-health");
  const status = byId("news-source-health-status");
  host.replaceChildren();

  const labels = {
    healthy: "ИСПРАВЕН",
    degraded: "СБОЙ ОПРОСА",
    stale: "УСТАРЕЛИ ДАННЫЕ",
    unknown: "НЕТ ПОДТВЕРЖДЕНИЯ"
  };
  const counts = { healthy: 0, degraded: 0, stale: 0, unknown: 0 };
  for (const source of result.data) {
    const availability = Object.hasOwn(counts, source.availability) ? source.availability : "unknown";
    counts[availability] += 1;
  }
  const total = result.data.length;
  const healthy = counts.healthy;
  status.className = counts.degraded || counts.stale ? "provider-pill error" : "provider-pill pending";
  if (total && healthy === total) status.className = "provider-pill";
  status.textContent = total
    ? healthy + "/" + total + " ИСПРАВНЫ"
    : "НЕТ ДАННЫХ";

  if (!total) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "Проверка источников ещё не выполнялась.";
    host.append(empty);
    return;
  }

  for (const source of result.data) {
    const availability = Object.hasOwn(counts, source.availability) ? source.availability : "unknown";
    const card = document.createElement("article");
    card.className = "news-source-card " + availability;

    const heading = document.createElement("div");
    heading.className = "news-source-card-heading";
    const name = document.createElement("strong");
    name.textContent = source.source_name;
    const state = document.createElement("span");
    state.className = "news-source-state";
    state.textContent = labels[availability];
    heading.append(name, state);

    const details = document.createElement("p");
    details.className = "news-source-details";
    const attempt = source.last_attempt_at ? new Date(source.last_attempt_at) : null;
    const attemptLabel = attempt && !Number.isNaN(attempt.getTime())
      ? "Опрос: " + attempt.toLocaleString()
      : "Опрос ещё не выполнялся";
    const successLabel = source.last_success_at
      ? "Последний успех: " + new Date(source.last_success_at).toLocaleString()
      : "Успешных опросов пока нет";
    details.textContent = attemptLabel + " · " + successLabel;

    const footer = document.createElement("div");
    footer.className = "news-source-footer";
    const meta = [];
    if (source.last_http_status !== null) meta.push("HTTP " + source.last_http_status);
    if (source.last_success_item_count > 0) meta.push(source.last_success_item_count + " публикаций при последнем успехе");
    if (source.last_error_code) meta.push("Ошибка: " + source.last_error_code);
    if (source.latest_published_at) {
      const published = new Date(source.latest_published_at);
      if (!Number.isNaN(published.getTime())) meta.push("Последняя публикация: " + published.toLocaleString());
    }
    footer.textContent = meta.join(" · ") || "Дополнительных сведений пока нет";

    card.append(heading, details, footer);
    host.append(card);
  }
}

function drawBTCChart(candles) {
  const host = byId("btc-chart");
  host.replaceChildren();
  const values = candles.map((item) => Number(item.close)).filter(Number.isFinite);
  if (!values.length) return;
  const width = 900, height = 230, pad = 12;
  const min = Math.min(...values), max = Math.max(...values);
  const spread = max - min || 1;
  const points = values.map((value, index) => {
    const x = pad + (index / Math.max(values.length - 1, 1)) * (width - 2 * pad);
    const y = height - pad - ((value - min) / spread) * (height - 2 * pad);
    return x.toFixed(1) + "," + y.toFixed(1);
  }).join(" ");
  const svgNS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(svgNS, "svg");
  svg.setAttribute("viewBox", "0 0 " + width + " " + height);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "BTC USDT daily closing price over the latest " + values.length + " days");
  const line = document.createElementNS(svgNS, "polyline");
  line.setAttribute("points", points);
  line.setAttribute("class", "price-line");
  svg.append(line);
  const last = document.createElementNS(svgNS, "circle");
  last.setAttribute("cx", String(width - pad));
  last.setAttribute("cy", String(height - pad - ((values[values.length - 1] - min) / spread) * (height - 2 * pad)));
  last.setAttribute("r", "4");
  last.setAttribute("class", "price-point");
  svg.append(last);
  host.append(svg);
  byId("btc-period").textContent = candles.length + " дневных свечей";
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

async function loadHistoricalResearch() {
  const days = Number(byId("research-days").value || 365);
  const response = await fetch("/v1/research/btc/history?days=" + encodeURIComponent(days) + "&horizons=1,7,30", { cache: "no-store" });
  if (!response.ok) throw new Error("Historical research endpoint returned HTTP " + response.status);
  const report = await response.json();
  const host = byId("research-table");
  host.replaceChildren();
  const labels = { "1": "1 день", "7": "7 дней", "30": "30 дней" };
  for (const [horizon, item] of Object.entries(report.horizons || {})) {
    const row = document.createElement("tr");
    const values = [
      labels[horizon] || (horizon + " наблюдений"),
      String(item.sample_count),
      item.realized_volatility_pct == null ? "Недостаточно данных" : item.realized_volatility_pct.toFixed(4) + "%",
      item.absolute_move_p95_pct == null ? "—" : item.absolute_move_p95_pct.toFixed(4) + "%",
      item.absolute_move_p99_pct == null ? "—" : item.absolute_move_p99_pct.toFixed(4) + "%",
      item.holdout_exceedance_rate_pct == null ? "Не рассчитано" : item.holdout_exceedance_rate_pct.toFixed(2) + "%"
    ];
    for (const value of values) {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.append(cell);
    }
    host.append(row);
  }
  if (!host.children.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 6;
    cell.className = "empty-state";
    cell.textContent = "Нет исторических наблюдений.";
    row.append(cell);
    host.append(row);
  }
  const quality = report.data_quality || {};
  byId("research-summary").textContent =
    "Период: " + report.requested_days + " дней · свечей: " + quality.candle_count +
    " · метод: хронологическая выборка train/holdout · " + (report.research_only ? "ТОЛЬКО ИССЛЕДОВАНИЕ" : "СТАТУС НЕИЗВЕСТЕН");
  byId("research-quality").textContent =
    "Качество: " + (quality.status || "unknown") + " · пропусков дневных интервалов: " +
    (quality.gap_count ?? "—") + " · последняя закрытая свеча: " +
    (quality.last_candle_at ? new Date(quality.last_candle_at).toLocaleString() : "нет данных") +
    " · live thresholds updated: " + String(report.live_threshold_updated === true);
  byId("research-error").hidden = true;
}

async function refreshHistoricalResearch() {
  try {
    await loadHistoricalResearch();
  } catch (problem) {
    byId("research-error").textContent = "Историческая аналитика недоступна: " +
      (problem instanceof Error ? problem.message : "неизвестная ошибка");
    byId("research-error").hidden = false;
  }
}

async function loadThorchainResearch() {
  const days = Number(byId("research-days").value || 365);
  const response = await fetch("/v1/research/thorchain/btc-pool?days=" + encodeURIComponent(days) + "&horizons=1,7,30", { cache: "no-store" });
  if (!response.ok) throw new Error("THORChain historical research returned HTTP " + response.status);
  const report = await response.json();
  const host = byId("thorchain-research-table");
  host.replaceChildren();
  const horizonLabels = { "1": "1 день", "7": "7 дней", "30": "30 дней" };
  const series = [
    ["Глубина BTC (BTC)", report.asset_depth],
    ["Глубина RUNE (RUNE)", report.rune_depth],
    ["Ликвидность (USD)", report.liquidity_usd]
  ];
  for (const [seriesLabel, seriesReport] of series) {
    for (const [horizon, item] of Object.entries(seriesReport?.horizons || {})) {
      const row = document.createElement("tr");
      const values = [
        seriesLabel,
        horizonLabels[horizon] || (horizon + " наблюдений"),
        String(item.sample_count),
        item.realized_volatility_pct == null ? "Недостаточно данных" : item.realized_volatility_pct.toFixed(4) + "%",
        item.absolute_move_p95_pct == null ? "—" : item.absolute_move_p95_pct.toFixed(4) + "%",
        item.absolute_move_p99_pct == null ? "—" : item.absolute_move_p99_pct.toFixed(4) + "%",
        item.holdout_exceedance_rate_pct == null ? "Не рассчитано" : item.holdout_exceedance_rate_pct.toFixed(2) + "%"
      ];
      for (const value of values) {
        const cell = document.createElement("td");
        cell.textContent = value;
        row.append(cell);
      }
      host.append(row);
    }
  }
  if (!host.children.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 8;
    cell.className = "empty-state";
    cell.textContent = "Нет исторических наблюдений.";
    row.append(cell);
    host.append(row);
  }
  const quality = report.data_quality || {};
  byId("thorchain-research-summary").textContent =
    "Пул " + report.pool + " · период " + report.requested_days + " дней · точек " +
    quality.observation_count + " · " + (report.research_only ? "ТОЛЬКО ИССЛЕДОВАНИЕ" : "СТАТУС НЕИЗВЕСТЕН");
  byId("thorchain-research-quality").textContent =
    "Качество: " + (quality.status || "unknown") + " · пропусков: " +
    (quality.gap_count ?? "—") + " · последняя точка: " +
    (quality.last_observation_at ? new Date(quality.last_observation_at).toLocaleString() : "нет данных") +
    " · USD liquidity observations: " + String(report.liquidity_usd?.observation_count ?? 0) +
    " · исключено неположительных значений BTC/RUNE: " +
    String((report.asset_depth?.excluded_nonpositive_observations ?? 0) + (report.rune_depth?.excluded_nonpositive_observations ?? 0));
  const state = byId("thorchain-research-status");
  state.className = "provider-pill " + (quality.status === "checked" ? "ok" : "pending");
  state.textContent = "ИСТОРИЯ: " + String(quality.status || "unknown").toUpperCase();
  const correlationHost = byId("btc-pool-correlation");
  correlationHost.replaceChildren();
  const correlationLabels = {
    asset_depth: "BTC return ↔ BTC pool depth",
    rune_depth: "BTC return ↔ RUNE pool depth",
    liquidity_usd: "BTC return ↔ USD liquidity"
  };
  const correlationMetrics = report.btc_pool_correlation?.metrics || {};
  for (const [field, label] of Object.entries(correlationLabels)) {
    const metric = correlationMetrics[field] || {};
    const row = document.createElement("tr");
    for (const value of [
      label,
      String(metric.paired_sample_count ?? 0),
      metric.pearson_r == null ? "—" : metric.pearson_r.toFixed(4),
      metric.status || "unknown"
    ]) {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.append(cell);
    }
    correlationHost.append(row);
  }
  byId("btc-pool-correlation-note").textContent =
    "Метод: совпадающие UTC-дни · Pearson r · минимум " +
    String(correlationMetrics.asset_depth?.min_required_samples ?? 30) +
    " пар. BTC candles: " + String(report.btc_data_quality?.daily_candle_count ?? 0) +
    ". Это описательная связь, не причинность и не сигнал.";
  byId("thorchain-research-error").hidden = true;
}

async function refreshThorchainResearch() {
  try {
    await loadThorchainResearch();
  } catch (problem) {
    byId("thorchain-research-error").textContent = "Аналитика пула недоступна: " +
      (problem instanceof Error ? problem.message : "неизвестная ошибка");
    byId("thorchain-research-error").hidden = false;
    byId("thorchain-research-status").className = "provider-pill error";
    byId("thorchain-research-status").textContent = "ОШИБКА ИСТОРИИ";
  }
}

async function loadOrderBook() {
  const symbol = byId("orderbook-symbol").value || "BTCUSDT";
  const response = await fetch("/v1/market/orderbook/" + encodeURIComponent(symbol) + "?limit=1000", { cache: "no-store" });
  if (!response.ok) throw new Error("Order-book endpoint returned HTTP " + response.status);
  const book = await response.json();
  const synchronized = book.data_status === "sequence_synchronised" && !book.stale;
  const staleBook = book.data_status === "stale" || book.stale;
  const liquidityReview = book.liquidity_history_analysis?.status === "review_required";
  const historyWarming = book.liquidity_history_analysis?.status === "warming_up";
  byId("orderbook-status").className = "provider-pill " + (staleBook || liquidityReview ? "error" : synchronized && !historyWarming ? "ok" : "pending");
  byId("orderbook-status").textContent = staleBook ? "ПОТОК УСТАРЕЛ · ЛИКВИДНОСТЬ НЕИЗВЕСТНА"
    : liquidityReview ? "РЕЗКОЕ СОКРАЩЕНИЕ ГЛУБИНЫ · ПРОВЕРИТЬ"
    : synchronized && historyWarming ? "LIVE BOOK · ИСТОРИЧЕСКАЯ БАЗА ПРОГРЕВАЕТСЯ"
    : synchronized ? "LIVE BOOK · СИНХРОНИЗИРОВАН" : "REST SNAPSHOT / НЕПРОВЕРЕННЫЙ ПОТОК";
  byId("orderbook-spread").textContent = "Спред: " + book.spread_bps.toFixed(2) + " bps";
  byId("orderbook-depth-unit").textContent = "BID DEPTH, " + String(book.quote_currency || "QUOTE");
  byId("orderbook-ask-unit").textContent = "ASK DEPTH, " + String(book.quote_currency || "QUOTE");
  byId("orderbook-size-unit").textContent = "РАЗМЕР СДЕЛКИ, " + String(book.quote_currency || "QUOTE");
  byId("orderbook-history-bid-unit").textContent = "BID DEPTH ±0,5% · " + String(book.quote_currency || "QUOTE");
  byId("orderbook-history-ask-unit").textContent = "ASK DEPTH ±0,5% · " + String(book.quote_currency || "QUOTE");
  byId("orderbook-mid").textContent = "Mid: " + formatRaw(book.mid_price);
  const depthHost = byId("orderbook-depth");
  depthHost.replaceChildren();
  for (const [band, item] of Object.entries(book.depth_quote || {})) {
    const row = document.createElement("tr");
    for (const value of [band + "%", formatRaw(item.bid_quote), formatRaw(item.ask_quote),
      item.imbalance == null ? "—" : (item.imbalance * 100).toFixed(2) + "%"]) {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.append(cell);
    }
    depthHost.append(row);
  }
  const simHost = byId("orderbook-simulation");
  simHost.replaceChildren();
  for (const [size, item] of Object.entries(book.simulated_execution || {})) {
    const row = document.createElement("tr");
    const buy = item.buy, sell = item.sell;
    for (const value of [
      formatRaw(size) + " " + String(book.quote_currency || "quote"),
      buy.estimated_slippage_pct == null ? "нет данных" : buy.estimated_slippage_pct.toFixed(3) + "%",
      sell.estimated_slippage_pct == null ? "нет данных" : sell.estimated_slippage_pct.toFixed(3) + "%",
      "buy " + buy.fill_ratio_pct.toFixed(1) + "% / sell " + sell.fill_ratio_pct.toFixed(1) + "%"
    ]) {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.append(cell);
    }
    simHost.append(row);
  }
  byId("orderbook-walls").textContent = "Крупные видимые заявки (эвристика): " +
    String((book.visible_large_orders || []).length) + " · не считать гарантированной поддержкой/сопротивлением.";
  byId("orderbook-quality").textContent = "Источник: " + book.source + " · уровни bid/ask: " +
    book.book_levels.bids + "/" + book.book_levels.asks + " · " + book.data_status +
    " · возраст " + String(book.age_seconds ?? "—") + " сек. · update ID " + String(book.last_update_id ?? "—") +
    " · оценки не включают комиссии, задержку, скрытую ликвидность и рыночное воздействие.";
  const resilience = book.liquidity_history_analysis;
  if (resilience?.status === "review_required") {
    byId("orderbook-liquidity-alerts").textContent =
      "ВНИМАНИЕ: резкое сокращение глубины и/или исчезновение крупной видимой заявки. Глубина ниже часовой медианы более чем на 50%: "
      + String(Boolean(resilience.depth_collapse_detected)) + ". Исчезнувших видимых крупных заявок: "
      + String((resilience.previous_sample_walls_disappeared || []).length)
      + ". Порог предварительный, не откалиброван; требуется проверка.";
  } else if (resilience?.status === "observed") {
    byId("orderbook-liquidity-alerts").textContent =
      "История: " + String(resilience.sample_count) + " выборок за окно; исчезнувших крупных заявок между последними снимками: "
      + String((resilience.previous_sample_walls_disappeared || []).length)
      + "; текущих отслеживаемых крупных заявок: " + String((resilience.current_wall_persistence || []).length)
      + ". Это наблюдение, не доказательство spoofing.";
  } else {
    byId("orderbook-liquidity-alerts").textContent = "Анализ устойчивости глубины прогревается: нужно не менее 200 выборок примерно за 45 минут с контролем пропусков.";
  }
  byId("orderbook-error").hidden = true;
  try {
    const historyResponse = await fetch("/v1/market/orderbook/" + encodeURIComponent(symbol) + "/history?hours=24&limit=100", { cache: "no-store" });
    if (historyResponse.ok) {
      const history = await historyResponse.json();
      const host = byId("orderbook-history");
      host.replaceChildren();
      for (const sample of (history.data || []).slice(-20).reverse()) {
        const row = document.createElement("tr");
        const half = sample.depth_quote?.["0.5"] || {};
        for (const value of [
          new Date(sample.observed_at).toLocaleTimeString("en-GB", { timeZone: "UTC" }),
          Number(sample.spread_bps).toFixed(2),
          formatRaw(half.bid_quote),
          formatRaw(half.ask_quote),
          String(sample.last_update_id)
        ]) {
          const cell = document.createElement("td");
          cell.textContent = value;
          row.append(cell);
        }
        host.append(row);
      }
      if (!history.count) host.innerHTML = '<tr><td colspan="5" class="empty-state">История ещё не накоплена.</td></tr>';
    }
  } catch (_) {
    byId("orderbook-history").innerHTML = '<tr><td colspan="5" class="empty-state">Исторический ряд временно недоступен.</td></tr>';
  }
}

async function refreshOrderBook() {
  try {
    await loadOrderBook();
  } catch (problem) {
    byId("orderbook-status").className = "provider-pill error";
    byId("orderbook-status").textContent = "СТАКАН НЕДОСТУПЕН";
    byId("orderbook-error").textContent = "Ликвидность неизвестна: " +
      (problem instanceof Error ? problem.message : "неизвестная ошибка");
    byId("orderbook-error").hidden = false;
  }
}


function formatRatio(value) {
  if (value === undefined || value === null || value === "") return "—";
  const number = Number(value);
  return Number.isFinite(number) ? (number * 100).toFixed(1) + "%" : "—";
}

async function loadCopyTrading() {
  const market = byId("copy-trading-market").value;
  const sort = byId("copy-trading-sort").value;
  const query = new URLSearchParams({
    inst_type: market,
    sort_type: sort,
    page: "1",
    limit: "10",
    min_lead_days: "3"
  });
  const response = await fetch("/v1/copy-trading/leaderboard?" + query.toString(), { cache: "no-store" });
  if (!response.ok) throw new Error("OKX leaderboard returned " + response.status);
  const data = await response.json();
  const body = byId("copy-trading-table");
  body.replaceChildren();
  if (!Array.isArray(data.traders) || data.traders.length === 0) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 7;
    cell.className = "empty-state";
    cell.textContent = "Биржа не вернула трейдеров по выбранным фильтрам.";
    row.appendChild(cell);
    body.appendChild(row);
  }
  for (const trader of data.traders || []) {
    const row = document.createElement("tr");
    const nameCell = document.createElement("td");
    const name = document.createElement("strong");
    name.textContent = trader.nickname || "Без имени";
    const code = document.createElement("small");
    code.className = "copy-trader-code";
    code.textContent = "OKX · " + (trader.unique_code || "—");
    nameCell.append(name, code);
    const values = [
      trader.pnl_90d === null ? "—" : formatRaw(trader.pnl_90d),
      formatRatio(trader.pnl_ratio_90d),
      formatRatio(trader.win_ratio),
      trader.aum === null ? "—" : formatRaw(trader.aum),
      trader.lead_days ?? "—",
      trader.copy_trader_count ?? "—"
    ];
    row.appendChild(nameCell);
    for (const value of values) {
      const cell = document.createElement("td");
      cell.textContent = String(value);
      row.appendChild(cell);
    }
    const profileCell = document.createElement("td");
    const profileButton = document.createElement("button");
    profileButton.type = "button";
    profileButton.className = "refresh-button copy-profile-button";
    profileButton.dataset.traderCode = trader.unique_code || "";
    profileButton.textContent = "Подробнее";
    profileCell.appendChild(profileButton);
    row.appendChild(profileCell);
    body.appendChild(row);
  }
  const cacheStatus = data.cache?.status || "unknown";
  const cacheAge = Number(data.cache?.age_seconds || 0);
  const staleLabel = cacheStatus === "stale"
    ? " · УСТАРЕВШИЕ ДАННЫЕ · " + Math.floor(cacheAge / 60) + " мин"
    : "";
  byId("copy-trading-status").className = "provider-pill " +
    (cacheStatus === "stale" ? "pending" : (data.traders?.length ? "ok" : "pending"));
  byId("copy-trading-status").textContent =
    (data.traders?.length ? "OKX · EXCHANGE DATA" : "НЕТ ДАННЫХ") + staleLabel;
  byId("copy-trading-version").textContent =
    "Версия рейтинга: " + (data.data_version || "—") + " · Страница " + data.page + " из " + data.total_pages +
    " · Кэш: " + cacheStatus + " · Возраст: " + cacheAge + " сек.";
  byId("copy-trading-quality").textContent = data.notice;
  byId("copy-trading-error").hidden = true;
}


async function loadCopyTradingProfile(code) {
  const panel = byId("copy-trading-profile");
  panel.hidden = false;
  panel.textContent = "Загружаем публичную историю трейдера…";
  const market = byId("copy-trading-market").value;
  const response = await fetch("/v1/copy-trading/traders/" + encodeURIComponent(code) +
    "?inst_type=" + encodeURIComponent(market) + "&last_days=4&position_limit=100", { cache: "no-store" });
  if (!response.ok) throw new Error("Trader profile returned " + response.status);
  const profile = await response.json();
  panel.replaceChildren();
  const heading = document.createElement("h3");
  heading.textContent = "Профиль OKX · " + profile.unique_code;
  panel.appendChild(heading);
  const notice = document.createElement("p");
  const profileCacheStatus = profile.cache?.status || "unknown";
  const profileCacheAge = Number(profile.cache?.age_seconds || 0);
  notice.textContent = "Биржевые данные, не независимый аудит. История закрытых позиций ограничена последними тремя месяцами; переводы и полный lifetime PnL не сверены. " +
    "Состояние кэша: " + profileCacheStatus + ", возраст данных: " + profileCacheAge + " сек." +
    (profileCacheStatus === "stale" ? " Данные устарели; не использовать для новых торговых решений." : "");
  panel.appendChild(notice);
  const stats = document.createElement("p");
  stats.textContent = "Win ratio: " + formatRatio(profile.stats?.win_ratio) +
    " · Прибыльных дней: " + (profile.stats?.profit_days ?? "—") +
    " · Убыточных дней: " + (profile.stats?.loss_days ?? "—") +
    " · PnL копирующих: " + (profile.stats?.copy_trader_pnl ?? "—") +
    " " + (profile.stats?.currency ?? "");
  panel.appendChild(stats);
  const positionsTitle = document.createElement("h4");
  positionsTitle.textContent = "Текущие позиции (" + (profile.current_positions?.length ?? 0) + ")";
  panel.appendChild(positionsTitle);
  const positions = document.createElement("ul");
  for (const position of profile.current_positions || []) {
    const item = document.createElement("li");
    item.textContent = [position.instId, position.posSide, "плечо " + (position.lever ?? "—"),
      "UPnL " + (position.upl ?? "—"), "открыта " + (position.openTime ?? "—")].filter(Boolean).join(" · ");
    positions.appendChild(item);
  }
  if (!positions.children.length) {
    const item = document.createElement("li");
    item.textContent = "Открытых позиций не возвращено.";
    positions.appendChild(item);
  }
  panel.appendChild(positions);
  const historyTitle = document.createElement("h4");
  historyTitle.textContent = "Закрытые позиции (доступная выборка)";
  panel.appendChild(historyTitle);
  const history = document.createElement("ul");
  for (const position of (profile.closed_positions_last_three_months || []).slice(0, 10)) {
    const item = document.createElement("li");
    item.textContent = [position.instId, position.posSide, "PnL " + (position.pnl ?? "—"),
      "PnL % " + formatRatio(position.pnlRatio), "плечо " + (position.lever ?? "—")].join(" · ");
    history.appendChild(item);
  }
  panel.appendChild(history);
  const coverage = document.createElement("p");
  coverage.textContent = "Полная кривая капитала подтверждена: нет. Verified ranking: нет. Данные профиля используются только для исследования.";
  panel.appendChild(coverage);
}

async function refreshCopyTrading() {
  try {
    await loadCopyTrading();
  } catch (problem) {
    byId("copy-trading-status").className = "provider-pill error";
    byId("copy-trading-status").textContent = "OKX НЕДОСТУПЕН";
    byId("copy-trading-error").textContent = "Не удалось получить публичный рейтинг: " +
      (problem instanceof Error ? problem.message : String(problem));
    byId("copy-trading-error").hidden = false;
  }
}

async function refreshDashboard() {
  const button = byId("refresh-button");
  const error = byId("pool-error");
  button.disabled = true;
  error.hidden = true;
  try {
    await loadStatus();
    const results = await Promise.allSettled([loadBTC(), loadPools(), loadNews(), loadProtection(), loadHistoricalResearch(), loadThorchainResearch(), loadOrderBook(), loadCopyTrading(), loadNewsSourceHealth()]);
    try { await loadMarketAssets(); } catch (problem) {
      byId("market-assets-status").className = "provider-pill error";
      byId("market-assets-status").textContent = "COINGECKO НЕДОСТУПЕН";
      byId("market-assets-error").textContent = "Рыночный каталог недоступен: " + (problem instanceof Error ? problem.message : String(problem));
      byId("market-assets-error").hidden = false;
    }
    const failures = [];
    if (results[0].status === "rejected") {
      byId("btc-source-status").className = "provider-pill error";
      byId("btc-source-status").textContent = "BTC SOURCE ERROR";
      failures.push("BTC: " + String(results[0].reason));
    }
    if (results[1].status === "rejected") {
      setProviderState("error", "MIDGARD: НЕДОСТУПЕН");
      failures.push("THORChain: " + String(results[1].reason));
    }
    if (results[2].status === "rejected") {
      byId("news-error").textContent = "Новости: " + String(results[2].reason);
      byId("news-error").hidden = false;
      failures.push("Новости: " + String(results[2].reason));
    }
    if (results[3].status === "rejected") {
      byId("protection-state").className = "provider-pill error";
      byId("protection-state").textContent = "ЗАЩИТА: ДАННЫЕ НЕДОСТУПНЫ";
      byId("protection-summary").textContent = "Не удалось проверить входные данные. Считайте состояние риска заблокированным.";
      failures.push("Capital Protection: " + String(results[3].reason));
    }
    if (results[4].status === "rejected") {
      byId("research-error").textContent = "Историческая аналитика: " + String(results[4].reason);
      byId("research-error").hidden = false;
      failures.push("Historical research: " + String(results[4].reason));
    }
    if (results[5].status === "rejected") {
      byId("thorchain-research-error").textContent = "THORChain research: " + String(results[5].reason);
      byId("thorchain-research-error").hidden = false;
      failures.push("THORChain research: " + String(results[5].reason));
    }
    if (results[6].status === "rejected") {
      byId("orderbook-status").className = "provider-pill error";
      byId("orderbook-status").textContent = "СТАКАН НЕДОСТУПЕН";
      byId("orderbook-error").textContent = "Ликвидность неизвестна: " + String(results[6].reason);
      byId("orderbook-error").hidden = false;
      failures.push("Order book: " + String(results[6].reason));
    }

    if (results[7].status === "rejected") {
      byId("copy-trading-status").className = "provider-pill error";
      byId("copy-trading-status").textContent = "OKX НЕДОСТУПЕН";
      byId("copy-trading-error").textContent = "Публичный рейтинг недоступен: " + String(results[7].reason);
      byId("copy-trading-error").hidden = false;
      failures.push("Copy trading: " + String(results[7].reason));
    }
    if (results[8].status === "rejected") {
      byId("news-source-health-status").className = "provider-pill error";
      byId("news-source-health-status").textContent = "МОНИТОРИНГ НЕДОСТУПЕН";
      byId("news-source-health").textContent = "Состояние источников неизвестно. Не считайте предыдущие отметки подтверждением свежести.";
      failures.push("News source health: " + String(results[8].reason));
    }
    if (failures.length) {
      error.textContent = failures.join(" · ");
      error.hidden = false;
      byId("health-line").innerHTML = '<span class="status-dot amber"></span><span>Часть источников недоступна</span>';
    } else {
      byId("health-line").innerHTML = '<span class="status-dot"></span><span>API отвечает; BTC и THORChain данные получены</span>';
    }
    byId("last-refresh").textContent = "Последняя проверка: " + new Date().toLocaleString();
  } catch (problem) {
    byId("health-line").innerHTML = '<span class="status-dot amber"></span><span>API недоступен</span>';
    error.textContent = problem instanceof Error ? problem.message : "Неизвестная ошибка";
    error.hidden = false;
  } finally {
    button.disabled = false;
  }
}

byId("risk-audit-load").addEventListener("click", loadRiskAudit);
byId("risk-admin-token").addEventListener("keydown", (event) => {
  if (event.key === "Enter") loadRiskAudit();
});
byId("risk-audit-clear").addEventListener("click", () => {
  riskAdminToken = "";
  byId("risk-admin-token").value = "";
  byId("risk-audit-status").className = "provider-pill pending";
  byId("risk-audit-status").textContent = "ТРЕБУЕТСЯ ДОСТУП";
  byId("risk-audit-count").textContent = "—";
  byId("risk-audit-latest").textContent = "—";
  byId("risk-audit-source").textContent = "—";
  byId("risk-audit-table").replaceChildren();
  byId("risk-audit-message").textContent = "Токен очищен из памяти текущей вкладки.";
});
byId("refresh-button").addEventListener("click", refreshDashboard);
byId("market-asset-search").addEventListener("click", searchMarketAssets);
byId("market-asset-query").addEventListener("keydown", (event) => { if (event.key === "Enter") searchMarketAssets(); });
byId("market-assets-reset").addEventListener("click", () => { marketSearchActive = false; byId("market-asset-query").value = ""; loadMarketAssets(); });
setInterval(() => {
  if (marketSearchActive) searchMarketAssets();
  else loadMarketAssets().catch(() => {});
}, 60000);
byId("research-days").addEventListener("change", () => { refreshHistoricalResearch(); refreshThorchainResearch(); });
byId("orderbook-symbol").addEventListener("change", refreshOrderBook);
byId("copy-trading-refresh").addEventListener("click", refreshCopyTrading);
byId("copy-trading-market").addEventListener("change", refreshCopyTrading);
byId("copy-trading-sort").addEventListener("change", refreshCopyTrading);
byId("copy-trading-table").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-trader-code]");
  if (!button) return;
  try { await loadCopyTradingProfile(button.dataset.traderCode); }
  catch (problem) {
    const panel = byId("copy-trading-profile");
    panel.hidden = false;
    panel.textContent = "Не удалось загрузить профиль: " + (problem instanceof Error ? problem.message : String(problem));
  }
});
refreshDashboard();

byId("paper-portfolios-load").addEventListener("click", loadPaperPortfolios);
