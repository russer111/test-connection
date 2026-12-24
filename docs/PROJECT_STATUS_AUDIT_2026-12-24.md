# Аудит состояния проекта — 2026-12-24

Проверка выполнена по хронологии бесед, GitHub branches/commits/PR/Actions, логам CI, артефакту публичного soak-теста и текущему состоянию Railway. Все времена ниже — UTC.

## Краткий вывод

Проект находится на стадии **квалификации независимых источников рыночных данных и их изолированного длительного тестирования**. Сегодня впервые успешно завершён 15-минутный сбор реальных публичных BTC/USD данных одновременно с Coinbase Exchange и Kraken Spot v2. Это важный переход от unit/contract tests к живому сбору, но это ещё не длительный soak, не failover в основном коллекторе, не Paper Trading и не проверка прибыльности стратегий.

Торговое исполнение остаётся выключенным. CEX используются только для рыночных данных/аналитики; DEX остаются направлением поиска возможностей и исполнения. THORChain BTC Accumulator остаётся отдельным модулем мультиактивной платформы.

## Хронология за 24 декабря

### Ночной этап: Bybit и архитектура multi-venue

- CI #2499 — SUCCESS; Bybit-изменения и новый тест прошли; Railway и основная БД не затрагивались.
- Ветка `feature/multi-venue-market-data-failover`: Bybit collector с отдельным состоянием по паре, reconnect/snapshot, сбором стакана и сделок; feature выключен по умолчанию.
- Пользователь подтвердил архитектурное разделение: DEX — поиск возможностей/исполнение; CEX — только рыночные данные и аналитика, не CEX-торговля.

### Дневной этап: OKX, Coinbase, Kraken и quality gates

- CI #2577 — SUCCESS.
- CI #2579 — SUCCESS; усилены проверки последовательности OKX (`seqId`, `prevSeqId`, `action`) и целостности потока.
- CI #2582 — FAILURE: 1 672 passed, 7 failed; обнаружено рассогласование версии evidence contract (adapter/API v2 против storage v1 и неполного legacy fixture). Внесены согласующие исправления.
- Coinbase test cycle выявил `NameError` для `base_asset/quote_asset`; исправление внесено в коммит `9122aa2`.
- Ветка `feature/multi-venue-market-data-failover` продолжила работу над нормализацией Coinbase, строгим разбором Kraken Spot v2, checksum CRC32, хронологией и связностью сохранённой L2-истории.
- Последний подтверждённый полный CI этой ветки — #2675, commit `4826d9de1d051f95bc999e1484b7ef86680267a3`: **1 742 passed, 2 warnings**, все шаги workflow успешны (SQLite/PostgreSQL, lint, shell/JS, encrypted backup/isolated restore, Compose, DEMO и полный smoke).

### Первый публичный feed soak

Ветка: `feature/public-feed-soak-runner`, commit `6c59b4f7c2d090e227414874331458b4de6980f8`.

- Предшествующий CI #2726 завершился ошибкой; исправлен отсутствующий импорт `asyncio`.
- CI #2727 — SUCCESS.
- GitHub Actions Public Feed Soak run #29 (run ID `51637677458`) — SUCCESS.
- Сначала прошёл 4-минутный preflight, после него — отдельный 15-минутный soak. Оба этапа использовали отдельные disposable SQLite DB, не читали рабочий `DATABASE_URL`, не запускали API, не включали failover и не выполняли торговых операций.
- Проверены BTC:USD, top-10 L2 depth, Coinbase Exchange и Kraken Spot v2.

Результаты 15-минутного soak из загруженного и исследованного SQLite-артефакта:

| Метрика | Coinbase Exchange | Kraken Spot |
|---|---:|---:|
| L2 evidence rows | 14 853 | 137 565 |
| Trade evidence rows | 32 454 | 3 275 |
| Уникальные trade IDs | 32 454 | 3 275 |
| Дубли evidence hash / trade ID | 0 | 0 |
| L2 hash-chain links | 14 852 | 137 564 |
| Ошибки связности цепочки | 0 | 0 |

Дополнительно:
- 901 Coinbase stream checkpoint; все записи в SQLite помечены `cursor_confirmed=true`.
- Финальный Coinbase cursor совпал с последним сохранённым trade ID; финальный cursor gate — confirmed/consistent.
- Оба heartbeat в конце — `healthy`, `last_error=null`.
- Времена событий и получения данных в сохранённых L2-последовательностях монотонны.
- В тестовой БД нет записей Paper Trading (`paper_trading_runs=0`); остальные рабочие прикладные таблицы пусты. Это именно публичный feed soak, не Paper Trading.
- SQLite DB основного 15-минутного soak достигла 277 147 648 bytes (около 264 MiB); zip-артефакт GitHub Actions — 51 761 312 bytes. Такой рост требует отдельной проверки компактного хранения, retention и дискового бюджета перед часовыми/суточными тестами.
- Артефакт штатно истекает 2026-12-26 18:08:18 UTC. Его данные были скачаны и исследованы в ходе этой проверки; это не означает, что артефакт уже помещён в независимый R2 backup.

4-минутный preflight также сохранил: Coinbase 4 015 L2 / 5 424 trades; Kraken 20 712 L2 / 483 trades; 242 checkpoint. Финальный preflight gate прошёл.

### Compact L2 experiment и текущий CI failure

Ветка `design/compact-l2-evidence-storage`, PR #36, head `12b2f290bdd4`, base `feature/public-feed-soak-runner`. PR остаётся Draft/open, 17 файлов, +2 209 / -5; не слит.

Эксперимент исследует versioned compact L2 events, replay, сохранение точных decimal strings, native WebSocket frames и повторную проверку Kraken v2 CRC32. PR явно запрещает production DB writes, failover activation, Railway changes и trading execution.

- CI #2780 на более раннем commit — SUCCESS.
- CI #2790 и #2791 на текущей серии изменений — FAILURE: **1 791 passed, 1 failed, 2 warnings**.
- Точная причина единственного тестового падения: тест `test_kraken_native_snapshot_rejects_malformed_level_instead_of_dropping_it` передаёт malformed level с ключом `quantity` вместо Kraken v2 `qty`. Адаптер корректно отклоняет кадр сразу через `KrakenProtocolError`, но тест ожидает более поздний `VenueL2ReplayError` от compact-event bridge. Это несогласованность уровня/ожидания теста; не следует ослаблять строгую проверку адаптера. Исправить тест, чтобы он проверял ранний отказ адаптера, затем повторить полный CI.
- #2791 относится к экспериментальной ветке PR #36, а не к canonical `foundation/modular-bot` и не к успешному soak run #29.

## GitHub: что находится где

- Canonical working branch `foundation/modular-bot` на момент проверки имела head `759abf4992de35aa10ef935aba92b1c3cbc547ef` (последний commit 22 декабря). Сегодняшние multi-venue/soak/compact-L2 изменения в неё ещё не влиты.
- `feature/multi-venue-market-data-failover` head `4826d9de1d05...`, CI #2675 SUCCESS; отдельный feature branch, не слит.
- `feature/public-feed-soak-runner` head `6c59b4f7c2d0...`, CI #2727 и soak #29 SUCCESS; отдельный feature branch.
- `design/compact-l2-evidence-storage` head `12b2f290bdd4...`, PR #36 Draft/open, CI #2791 FAILURE.
- PR #35 (restore hardening), PR #34 (BTC paper valuation) и PR #32 (transaction security guard) остаются Draft/open и не должны автоматически сливаться. PR #32 остаётся на паузе согласно ранее принятому ограничению.
- Default branch `main` получил сегодня только operational/backup commits, в том числе `acabfc2f8f` (R2 backup retention code) и `12023a2550` (GitHub soak artifact retention 2 days).

## Backup status and gaps

- GitLab source backup run #7 (ID `51627493081`) — SUCCESS; monitor run #5 — SUCCESS.
- В логах run #7 проверены remote SHA:
  - `foundation/modular-bot`: `759abf4992de35aa10ef935aba92b1c3cbc547ef`
  - `feature/btc-paper-valuation-history`: `9b0ff3b3e84f2a6127c783ce0b7a7e46ab468ac7`
- Реальный GitLab workflow на `main` запускается по cron `7 16 * * *` (16:07 UTC) и зеркалирует эти две ветки плюс tags. Документ `docs/BACKUP_AND_CHANGE_POLICY.md` на canonical branch устарел: в нём указано 03:30 UTC и только одна ветка. Обновить документ.
- Сегодняшние три экспериментальные ветки (`feature/multi-venue-market-data-failover`, `feature/public-feed-soak-runner`, `design/compact-l2-evidence-storage`) в run #7 не зеркалировались. Это реальный gap резервирования.
- Cloudflare R2 full-history workflow — manual-only; документация прямо указывает, что Worker/bucket/upload/restore не подтверждены. Коммит о 30-дневном retention — код workflow, не доказательство активного R2 backup.
- GitHub soak artifact хранится 2 дня; его нужно сохранить отдельно до истечения, если требуется долговременная доказательная база.

## Railway

- Основной Railway project: API и PostgreSQL Online, без предупреждений/critical issues; последние deployment records датированы 18 декабря.
- Отдельный `btc-feed-soak-20261219` имеет environment `test`, но сейчас в environment status нет активных сервисов/deployments; Railway не участвовал в 15-минутном soak.
- Workspace trial: usage за текущий период $0.09, current bill $0.00, credit balance $4.49. Не запускать дополнительные Railway ресурсы без необходимости.

## Не выполнено / не доказано

- Нет часового, 6-часового или 24-часового публичного soak.
- Нет доказанной непрерывной работы после длительных reconnect/network interruptions.
- Нет активации Coinbase/Kraken/Bybit/OKX failover в основном MarketDataQualityReport/collector.
- Нет доказательства полноты рынка по множеству пар/активов; живой soak покрывает только BTC:USD и top-10 L2.
- Нет длительного Strategy-to-Paper Controller / Paper Trading run; нет подтверждения прибыльности стратегий.
- Нет live trading, CEX execution, wallet signing или transaction broadcast.
- Android APK и финальный portal acceptance не проверялись этим набором тестов.
- AIH и AI Model Intelligence/Orchestration остаются на паузе.

## Следующие шаги

1. Исправить только ожидание теста malformed Kraken frame в PR #36; сохранить строгий отказ адаптера; повторить CI до полного SUCCESS.
2. До 26 декабря сохранить важные данные артефакта #29 в долговременное независимое место; не полагаться на двухдневный retention GitHub.
3. Провести review compact-L2 benchmark и оценить хранение: текущий raw SQLite вырос примерно до 264 MiB за 15 минут.
4. Расширять soak постепенно: 1 час, затем 6 часов, затем 24 часа; сохранять метрики reconnects, heartbeat freshness, cursor continuity, missing/duplicate events, L2 chain integrity, latency и storage growth.
5. Добавить три экспериментальные ветки в покрытие GitLab backup и проверить remote SHA. Не считать их сохранёнными вне GitHub до успешной проверки.
6. Свести Coinbase/Kraken/Bybit/OKX evidence в единый строгий quality gate и доказать failover/recovery на одной и той же паре/venue lineage; все источники invalid/stale — блокировать сигнал.
7. Только после независимой проверки подключать источники к основному аналитическому контуру. CEX остаются read-only data providers; DEX execution остаётся отдельным путём.
8. После market-data qualification отдельно возвращаться к длительному Paper Trading. Реальные сделки не включать.

