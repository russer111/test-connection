# THORCHAIN BTC ACCUMULATOR — CHAT TRANSCRIPT

Формат: Markdown (обычный текст). Файл можно скачать с GitHub и загрузить вложением в новый чат ChatGPT.
Путь: docs/CHAT_TRANSCRIPT.md
Ветка: foundation/modular-bot

## Важное о полноте

Этот файл предназначен для последовательного накопления текстовой переписки по проекту. Он не синхронизируется с ChatGPT автоматически: обновление происходит только после того, как ассистент получил сообщение, смог выполнить запись в GitHub и проверил её чтением обратно.

Первоначальный файл включает дословные сообщения текущего доступного диалога и доступные сводки более ранней работы. Он НЕ является дословным экспортом всех старых чатов. Для полного исторического транскрипта следует дополнительно использовать официальный Export Data в ChatGPT.

---

# Диалог

## 2026-12-17 — Резервирование переписки и восстановление

### Пользователь
посоветуй,как нам с тобой надежно сохранить нашу переписку по нашей теме,чтоб всегда можно было тебе просмотрев весь предшествующий разговор вернуться к теме в случаях сбоев,глюков браузера,падения электропитания итд

### Ассистент
Предложил трёхуровневое сохранение:
1. Полный экспорт переписки ChatGPT через Settings → Data Controls → Export Data.
2. Отдельную базу знаний и восстановления проекта в GitHub.
3. Независимые копии в GitLab и отдельном облачном/офлайн-хранилище.

Объяснил, что память ChatGPT не является полным архивом сообщений, а GitHub сам по себе не получает доступ к истории чата автоматически.

### Пользователь
наверное сохраняй всею нашу переписку в отдельный файл на github,дополняй/обновляй его с каждым новым сообщением,если связь вдруг прекратится временно,то я скачав с github смогу развернуть диалог заново здесь,так?

### Ассистент
Подтвердил идею отдельного живого архива диалога. Уточнил ограничение: каждое обновление нужно явно записывать в GitHub; если соединение пропадёт до коммита, последней точкой восстановления останется предыдущая успешно сохранённая версия.

### Пользователь
текстовую часть(наши диалоги)сохраняй в отдельный файл такого формата который я всегда смогу сам взять и развернууть здесь в чате,и обновляй его почаще

### Ассистент
Создаёт отдельный переносимый текстовый транскрипт в формате Markdown (.md). Этот формат можно скачать с GitHub и загрузить в новый чат как обычный файл. В дальнейшем по каждому сообщению в рамках проекта ассистент должен добавлять новые реплики пользователя и свои ответы, сохранять файл в рабочую ветку GitHub и проверять его повторным чтением.

---

## Ранее зафиксированный контекст проекта (сводка, не дословная переписка)

### Цель проекта
THORCHAIN BTC ACCUMULATOR — Android-ориентированная аналитическая система с веб-порталом и Telegram-уведомлениями. Планируется развитие аналитики THORChain/BTC, DEX/LP, мониторинга рынка и новостей, защиты капитала и коммерческого портала.

### Репозиторий
- GitHub: https://github.com/russer111/test-connection
- Рабочая ветка: foundation/modular-bot
- Код и документация сохраняются в репозитории.
- GitLab-зеркало пока не настроено: пользователь обещал прислать ссылку после создания аккаунта.

### Принцип разработки
- Не заявлять, что функция реализована или протестирована, если это не подтверждено фактически.
- Существенные изменения коммитить в GitHub и проверять чтением обратно.
- Нужна независимая резервная копия вне GitHub.
- Не хранить секреты, seed-фразы, приватные ключи и пароли в публичном репозитории.

### Статус
Есть Python-каркас с read-only THORChain provider, paper mode и центральными заготовками риск-контроля. Полный тестовый прогон, APK, production-развёртывание и реальное торговое исполнение не подтверждены.
Есть документы по LP research/management, аналитике и защите капитала, резервированию и коммерциализации. Актуальное наличие документов проверять в GitHub.

---

# Правило дальнейшего ведения

После каждого нового сообщения пользователя по проекту:
1. Добавлять его текст в конец раздела «Диалог» с датой.
2. Добавлять ответ ассистента в том же порядке.
3. Отмечать выполненные действия, ссылки и commit SHA, если они есть.
4. Обновлять этот файл в GitHub в ветке foundation/modular-bot.
5. Сразу читать файл обратно и проверять, что последняя запись присутствует.
6. Только после успешной проверки сообщать, что архив обновлён.

Если запись не удалась, честно сообщать, что новое сообщение ещё не попало в архив. Не обещать фоновую или автоматическую синхронизацию: её нет.

Для восстановления: скачать этот файл через GitHub → загрузить его вложением в новый чат → написать «Продолжаем THORCHAIN BTC ACCUMULATOR. Прочитай приложенный транскрипт и восстанови контекст. Затем проверь актуальную ветку GitHub».


## 2026-12-17 — Сводная концепция портала и начало реализации

### Пользователь
ок. ну чтоже обобщи все начальные данные по проекту портала,концепцию,развитие,монетизацию,продвижение вдальнейшем,обдумай все еще тщательно по этапам реализации и давай приступать

### Ассистент
Подготовлен единый мастер-план портала `docs/PORTAL_PRODUCT_MASTER_PLAN.md`. Основная концепция: развить THORCHAIN BTC ACCUMULATOR в модульную Crypto Intelligence & Capital Protection Platform. Первый фокус — BTC и THORChain; архитектура должна расширяться на другие активы, сети, протоколы и DEX.

Согласованы следующие направления:
- Market Overview: единая картина рынка, BTC, THORChain, ликвидности, волатильности и рисков.
- BTC Accumulator: правила накопления, расчёт стоимости, историческая проверка и paper trading.
- THORChain Intelligence: пулы, свопы, комиссии, состояние сети и фундаментальные данные.
- DEX/LP: поиск пулов, оценка чистой доходности после IL/divergence loss, газа и выхода, сравнение с HODL.
- Crypto News Intelligence: непрерывный мониторинг источников, первоисточники, дедупликация, кластеры событий, оценка важности и Telegram-оповещения.
- Historical Research: история, графики, режимы рынка, event studies, аналоги, backtests и walk-forward проверки.
- Capital Protection Center: независимые детерминированные ограничения, контроль ликвидности/волатильности/экспозиции, circuit breakers, pause и kill switch.
- AI Specialist Advisors: отдельные помощники по BTC, THORChain, LP, новостям, исследованиям и рискам; ответы должны опираться на источники, а AI не может обходить risk engine.
- Responsive web/PWA first, Android app later on the same backend; Telegram alerts and portal notification centre.

Архитектурная рекомендация: начать с модульного монолита на Python с версионированным API, PostgreSQL для постоянных данных, отдельными worker-задачами для ingestion/news/analytics, Docker-переносимостью и наблюдаемостью. Не дробить систему на микросервисы раньше реальной необходимости.

План развития разбит на последовательные этапы:
0. Основа разработки, контракты данных, тесты, Docker, резервирование.
1. Read-only BTC/THORChain data MVP и первые страницы портала.
2. Исторические данные, BTC paper strategy, replay и benchmark.
3. News Intelligence и Telegram feed.
4. Фундаментальная база, исторические исследования и specialist advisors.
5. Capital Protection Center с детерминированными правилами и fault-injection тестами.
6. DEX/LP discovery и simulator.
7. Аккаунты, настройки пользователей и закрытая beta.
8. Публичный запуск и монетизация.
9. Расширение, API/B2B и возможные wallet-assisted workflows после отдельных проверок.

Коммерческая модель: бесплатный уровень для привлечения аудитории, затем Pro/Premium/VIP по подписке; реклама и спонсорство только после появления устойчивой аудитории; позднее — прозрачные affiliate-партнёрства и B2B/API. Ранее обсуждавшиеся цены являются гипотезами, а не утверждённым прайсом. Платная реклама не должна влиять на рейтинги, выводы и оценки риска.

Продвижение: сначала полезные открытые исследования и образовательные материалы, opt-in waitlist, небольшая beta-группа, публикация методологии и changelog; затем free launch, SEO-контент, демонстрации, участие в профильных сообществах без спама, измерение удержания и конверсии. Не масштабировать платную рекламу до подтверждения retention и unit economics.

Безопасность: сначала read-only/paper/simulation. Никаких seed-фраз и raw private keys. Никаких обещаний гарантированной доходности или полной защиты капитала. До запуска персонализированных крипторекомендаций и иных потенциально регулируемых функций в ЕС/Нидерландах требуется квалифицированная юридическая оценка.

Первый рабочий срез (vertical slice): проверить существующий каркас и тесты; добавить API health/provider status/read-only market snapshot; схемы БД для активов, источников и наблюдений; ingestion одного THORChain и одного BTC источника; адаптивный мобильный Market Overview; тестовое Telegram-уведомление; CI, Docker и проверку восстановления из резервной копии. Критерий результата: открыть портал на Android, увидеть данные с timestamp и freshness, понять состояние источников и получить тестовое уведомление. Торговое исполнение не входит в этот MVP.

Текущее состояние честно зафиксировано: в репозитории есть архитектурный Python scaffold и документы; полноценный портал, news pipeline, LP manager, APK и production risk controls ещё не реализованы. Полный pytest run и production deployment не подтверждены.

### Выполненные действия
- Создан `docs/PORTAL_PRODUCT_MASTER_PLAN.md`.
- README дополнен ссылкой на мастер-план.
- Далее обновляется этот транскрипт; каждый GitHub write проверяется повторным чтением.


## 2026-12-17 — Master plan and first implementation slice

### Пользователь
ок. ну чтоже обобщи все начальные данные по проекту портала,концепцию,развитие,монетизацию,продвижение вдальнейшем,обдумай все еще тщательно по этапам реализации и давай приступать

### Ассистент
Подготовлен и сохранён подробный документ `docs/PORTAL_PRODUCT_MASTER_PLAN.md` (концепция, целевая аудитория, разделы портала, общая архитектура, аналитика и Capital Protection, качество исследований, тарифы, продвижение, безопасность/приватность, правовые вопросы ЕС, этапы разработки и критерии готовности).

Основное позиционирование: Crypto Intelligence & Capital Protection Platform. Первые предметные области — BTC и THORChain; далее DEX/LP, мультичейн и другие протоколы. Интерфейс предлагается делать mobile-first web/PWA, а нативное Android-приложение — позднее на том же backend. Начальная архитектура — модульный Python backend, версионированный API, PostgreSQL, фоновые ingestion/analytics workers, Docker и наблюдаемость. Сначала read-only и paper mode; никаких live trades или автоматических транзакций в MVP.

Согласованы этапы: (0) фундамент и тестирование; (1) read-only BTC/THORChain portal MVP; (2) история и BTC paper strategy; (3) news intelligence и Telegram; (4) фундаментальная база, исторические исследования и AI advisors; (5) Capital Protection; (6) DEX/LP discovery и simulator; (7) аккаунты и закрытая beta; (8) публичный запуск/монетизация; (9) масштабирование, API/B2B и дальнейшие интеграции.

Коммерческая гипотеза: free tier как вход, Pro/Premium/VIP подписки, затем при достаточной аудитории ограниченная прозрачная реклама/спонсорство, позднее disclosed affiliate и B2B/API. Продвижение через публичные исследования, образовательный контент, Telegram, opt-in waitlist, beta-пользователей, SEO и демонстрации. Платное продвижение — только после подтверждения retention и unit economics. Цены остаются непроверенными гипотезами.

### Реально выполненная первая часть реализации
После проверки текущих файлов репозитория создан начальный read-only API vertical slice:
- `src/bot/api.py`: FastAPI endpoints `/health`, `/v1/system/status`, `/v1/thorchain/pools`; live execution явно выключен.
- `tests/test_api.py`: тесты health, read-only status и инъекции тестового провайдера.
- `.github/workflows/python-ci.yml`: GitHub Actions для pytest и Ruff.
- `Dockerfile`: контейнерный запуск API.
- README дополнен инструкцией запуска API, ссылками на master plan и recovery/transcript файлы.
- Master plan дополнен текущим статусом первой реализации.

Коммиты реализации:
- API: `5d5d6e55d9d1532facdcba401ed6d8b0a3b6a306`
- API tests: `685e6e59b6bca9ed0ee0dd7f2bd6f0a7cbfdff6e`
- GitHub Actions CI: `a2a617a127fbd199b74b30b664a45bd70f2bde09`
- Dockerfile: `0101267de3765f01c28ebd3be00e7492b4c83e9d`
- README: `0a217cfa42937942ef94523eab01c69f8138f15c`
- Master plan status update: `9351667dd563929aee2a6e9f5586665f616f6d95`

GitHub Actions run для коммита Dockerfile найден и был в статусе `in_progress` на момент записи. Успешный pytest/Ruff результат пока НЕ подтверждён. Не утверждать, что тесты прошли, пока не проверен финальный статус workflow.

Ссылки:
- Master plan: https://github.com/russer111/test-connection/blob/foundation/modular-bot/docs/PORTAL_PRODUCT_MASTER_PLAN.md
- API: https://github.com/russer111/test-connection/blob/foundation/modular-bot/src/bot/api.py
- CI: https://github.com/russer111/test-connection/blob/foundation/modular-bot/.github/workflows/python-ci.yml
- Dockerfile: https://github.com/russer111/test-connection/blob/foundation/modular-bot/Dockerfile


### Проверка первого CI и исправление lint-конфигурации
Первый GitHub Actions run завершился с общей ошибкой из-за Ruff lint, но в его логах подтверждено: `pytest -q` — **6 passed, 1 warning**. Ruff новой версии включил дополнительные семейства правил и сообщил о 16 style/lint замечаниях, в основном в ранее существовавшем scaffold. Это не было ошибкой тестов или runtime API.

Для предсказуемого CI в `pyproject.toml` явно зафиксирован базовый набор Ruff: `E4, E7, E9, F`. Коммит настройки: `ea9accfc76adb65d174aa24206f61d471973c26d`. После этого требуется повторная проверка GitHub Actions; успешный lint пока не подтверждён.


### Продолжение работы после первой CI-проверки
Ассистент сообщил пользователю, что первый технический срез создан, но портал пока не имеет полноценного frontend. Также честно сообщил о сбое CI и начал разбирать его причину.

Уточнённый результат GitHub Actions:
- `pytest -q`: **6 passed, 1 warning**.
- `ruff check .`: job завершился ошибкой из-за 16 lint/style замечаний (часть в ранее существовавших файлах).
- В `pyproject.toml` добавлен явный стабильный набор Ruff правил: `E4, E7, E9, F`; коммит `ea9accfc76adb65d174aa24206f61d471973c26d`.
- Повторный запуск workflow для этой настройки пока не обнаружен, поэтому чистый lint не подтверждён.
- Master plan обновлён с честным статусом CI, коммит `a14a9d27409252690fc25cea7e04b0378a7193d6`.

Последующие коммиты транскрипта и документации фиксируют этот результат. Текущая ближайшая техническая задача: получить успешную повторную CI-проверку, затем добавить устойчивое хранение market observations и историю BTC/THORChain, а после этого построить реальный mobile-first frontend поверх API.


## 2026-12-17 — Первый интерфейс портала и успешная CI-проверка

### Продолжение реализации
Добавлен мобильный responsive dashboard, доступный по корневому адресу `/` FastAPI-приложения:
- `src/bot/static/index.html` — русскоязычная панель и навигация по будущим разделам.
- `src/bot/static/styles.css` — тёмный адаптивный интерфейс для смартфонов и desktop.
- `src/bot/static/app.js` — загрузка состояния API и пулов THORChain; отображение ошибок источника.
- `src/bot/api.py` теперь обслуживает главную страницу и статические ресурсы.
- `tests/test_api.py` дополнен проверкой главной страницы и CSS-ресурса.
- README и мастер-план обновлены.

Интерфейс честно показывает неподключённые модули BTC history, news, LP и Capital Protection как будущие задачи. Значения глубины и объёма THORChain отображаются в исходных единицах Midgard, без ложного обозначения как USD.

### Результат автоматических проверок
GitHub Actions run `50059506169` завершился успешно на commit `845a9dcb4dc1e648865b2d4b93d5904b1bd71e38`:
- `pytest -q`: **7 passed, 1 warning**.
- `ruff check .`: **All checks passed**.
- Все шаги job завершились со статусом success.

Это подтверждает тесты scaffold/API и статической страницы, а также lint. Это не является проверкой живого Midgard API, фактического запуска Docker, production-развёртывания или торговых функций.

### Коммиты интерфейса
- Обслуживание frontend из API: `9779055eba432da2c13cfd2e0e2a0cdc3c92e942`
- Главная страница: `e4c5ba7f5947955a71d1b3cee096bcffe58750b0`
- Адаптивные стили: `6886b688c0c7c1254773d7dc1adfe884944b61e9`
- Подключение API в браузере: `7b5944de47e2535907eafc30082ac13727b324f5`
- Тест главной страницы и assets: `845a9dcb4dc1e648865b2d4b93d5904b1bd71e38`
- Мастер-план и README также обновлены; ссылки доступны в репозитории.

Следующая техническая задача: добавить устойчивое хранилище market observations и историю BTC/THORChain, затем графики и первый полноценный Market Overview. После этого развивать news pipeline и Capital Protection по утверждённым этапам.


## 2026-12-17 — Пользователь поручил продолжать разработку: хранилище, история BTC/THORChain и сборщик

### Пользователь
да,работай

### Ассистент
Продолжена реализация проекта в ветке `foundation/modular-bot`. Цель следующего рабочего этапа — долговременное хранение BTC/THORChain данных, исторические ряды и регулярный сбор без необходимости держать портал открытым.

### Реализовано в коде
1. `src/bot/providers/binance.py`
   - Read-only клиент публичного Binance Spot Market Data API.
   - Получает BTCUSDT OHLCV свечи по allow-list интервалов.
   - Проверяет лимит свечей, парсит значения в Decimal и timestamp в UTC.
   - API не требует ключа и не имеет торговых полномочий.

2. `src/bot/providers/thorchain.py`
   - Добавлен метод получения исторических pool depth/price buckets через Midgard `/history/depths/{pool}`.

3. `src/bot/storage.py`
   - SQLAlchemy async storage.
   - Таблицы `btc_candles` и `thorchain_pool_snapshots`.
   - Уникальные ключи для BTC candle bucket и THORChain pool/time.
   - Сохранение и обновление свечей, сохранение текущих снимков и исторических Midgard buckets.
   - SQLite для локальной разработки; PostgreSQL через asyncpg по `DATABASE_URL`.

4. `src/bot/api.py`
   - Подключено хранилище и lifecycle инициализации.
   - Добавлен `GET /v1/market/btc/candles`.
   - Расширен `GET /v1/thorchain/pools`: текущие пулы сохраняются в базу.
   - Расширен `GET /v1/thorchain/pools/{pool}/history`: получает и сохраняет исторические интервалы Midgard; при сбое источника использует локальный cache, если он существует.
   - BTC API явно маркирует fallback кеша как `stale_fallback=true`.

5. `src/bot/collector.py`
   - Фоновый read-only сборщик: последние 3 минутные свечи BTCUSDT и доступные THORChain пулы.
   - По умолчанию цикл 60 секунд, минимум 15 секунд.
   - Сбой одного внешнего источника логируется отдельно и не останавливает следующий цикл.

6. `docker-compose.yml`
   - PostgreSQL 16, API и отдельный collector service.
   - Named volume для данных PostgreSQL.
   - Healthcheck базы и запуск зависимых сервисов после её готовности.
   - Пароль передаётся через `.env`; реальный секрет не сохраняется в Git.

7. Frontend
   - Добавлен BTC daily-close card и SVG-график по последним 90 дневным свечам.
   - Отдельные статусы BTC и Midgard; ошибки одного источника не должны маскировать статус другого.
   - Подпись подчёркивает, что это последнее дневное закрытие, а не live tick.

8. Документация
   - Создан `docs/MARKET_DATA_AND_STORAGE.md`.
   - README содержит команды локального запуска и Docker Compose.
   - `.env.example` дополнен DATABASE_URL, POSTGRES_PASSWORD placeholder и COLLECTOR_INTERVAL_SECONDS.
   - Master plan обновлён фактическим статусом и ограничениями.

### Проверки
Первый тестовый запуск обнаружил ошибочное ожидание в тесте: endpoint корректно вернул текущий snapshot и исторический bucket (2 записи), а тест ожидал 1. Исправлена проверка.
Затем Ruff выявил 2 простые проблемы (неиспользуемое исключение и импорт); они исправлены.

Успешный GitHub Actions run:
- Run ID: `50063829953`
- Commit, на котором проверялась новая CI конфигурация: `fab045f3f16f5dbbfe76e1f96dd42c9a788c9397`
- `pytest -q`: **15 passed, 1 warning**.
- PostgreSQL 16 service + integration test: success.
- `ruff check .`: All checks passed.
- `docker build --tag thorchain-btc-accumulator:ci .`: success.

Важно: проверен Docker image build, но не полный запуск Docker Compose stack. Также не подтверждены реальные внешние API-вызовы из развёрнутого приложения, backup/restore, production hosting и непрерывный uptime.

### Официальные источники API
- Binance public market data FAQ: https://github.com/binance/binance-spot-api-docs/blob/master/faqs/market_data_only.md
- Binance kline endpoint docs: https://github.com/binance/binance-spot-api-docs/blob/master/rest-api.md#klinecandlestick-data
- Midgard API docs: https://midgard.thorchain.network/v2/doc
- THORChain data source guide: https://dev.thorchain.org/concepts/connecting-to-thorchain.html

### Следующий этап
1. Проверить полный Docker Compose запуск с PostgreSQL, API и collector.
2. Добавить Alembic migrations, readiness/health checks, encrypted backup/restore.
3. Провести live smoke tests внешних источников, зафиксировать freshness/error states.
4. Улучшить Market Overview: live BTC quote отдельно от daily close, интервалы и более удобный график.
5. Далее продолжать в историческую аналитику, event/news pipeline и Capital Protection.


### Дополнительное усиление проверки инфраструктуры
После успешного run `50063829953` добавлен следующий уровень CI:
- `docker compose config --quiet` для проверки Compose-конфигурации.
- Полный `docker compose up -d --build` с PostgreSQL, API и collector.
- Smoke tests HTTP `/health` и `/v1/system/status`.
- Автоматический cleanup через `docker compose down -v`.

Коммит workflow: `770182235cebef0ffdd3033e9a00f52b73932731`.
GitHub Actions run `50064091967` создан и на момент последней проверки находился на этапе инициализации PostgreSQL service; результат полного Compose smoke test ещё не подтверждён.

### Подтверждённые результаты предыдущего уровня
GitHub Actions run `50063829953` успешно завершился:
- 15 passed, 1 warning.
- PostgreSQL 16 integration test — success.
- Ruff — all checks passed.
- Docker image build — success.

Обновлены:
- `docs/PORTAL_PRODUCT_MASTER_PLAN.md` — commit `236cae0c441101645b30a6fa67b39c46fbd5089e`.
- README — commit `0e34e10fe711332a3c120dfbfe25beb915c5f50d`.
- Транскрипт — этот коммит.

Не заявлять полный Compose deployment успешным, пока run `50064091967` не завершится success.


## 2026-12-17 — Приоритет надёжности и успешная полная проверка Docker Compose

### Пользователь
да,смотри как главное-надежность работы в будущем

### Ассистент
Подтверждён приоритет: надёжность, целостность данных и безопасное поведение при отказах важнее скорости добавления функций. Принцип системы: лучше явно перейти в degraded/paused и сообщить об ошибке, чем продолжить работу на устаревших, неполных или противоречивых данных.

### Проверка ранее ожидавшегося CI run
GitHub Actions run `50064091967` завершился со статусом **success**. Успешны все шаги:
- SQLite и PostgreSQL tests;
- Ruff lint;
- Docker Compose configuration validation;
- full Docker Compose build/start smoke test для PostgreSQL, API и collector;
- HTTP smoke checks `/health` и `/v1/system/status`;
- cleanup контейнеров.

Это подтверждает интеграционную сборку и запуск стека в среде CI. Это не доказывает production uptime, реальную отказоустойчивость между хостами, доступность внешних API из production, backup/restore или защиту капитала.

### Новый документ надёжности
Создан `docs/RELIABILITY_ENGINEERING_AND_OPERATIONS.md`, commit `bfb07a010b7c6a53125e50ed3f64df900c77f62f`.

Документ фиксирует:
- fail-closed для критических stale/missing/conflicting data;
- разделение liveness и dependency-aware readiness;
- таймауты, bounded retries, backoff, circuit breakers, source freshness и gap detection;
- watchdog/heartbeat фонового сборщика;
- Alembic migrations и единый migration step вместо конкурирующего create_all на старте нескольких процессов;
- зашифрованные off-host backups и обязательные изолированные restore drills;
- независимость deterministic risk engine от AI/news/Telegram;
- мониторинг, incident response, rollback и release gates;
- предварительные SLO-кандидаты, которые нельзя выдавать за достигнутые гарантии.

### Обновлённые документы
- README обновлён: commit `7dccb6b3fbe2d519e64f71dc9f38d56a46491fd2`.
- Master plan дополнен обязательной reliability-first политикой и следующим порядком работ: commit `220586ecaf2170d1a5a22052ff1b661de96a622a`.
- Этот транскрипт дополнен текущей записью; после записи требуется read-back.

### Следующий порядок реализации
1. Alembic migrations и единый управляемый migration step.
2. Readiness с реальной проверкой PostgreSQL и версии схемы.
3. Provider timeout/retry/circuit breaker, freshness/gap checks и collector watchdog.
4. Зашифрованные резервные копии вне production host и тест восстановления.
5. Внешний мониторинг, incident/rollback runbook.
6. Затем расширение аналитики, news и Capital Protection с fault-injection тестами.

GitLab/off-site mirror пока не настроен: ожидается URL отдельного репозитория. До его предоставления GitHub остаётся единственной подключённой удалённой копией кода.

## 2026-12-17 — Alembic, readiness checks and disaster-recovery scripts

### Пользователь
продолжай

### Выполненная работа
1. Добавлен Alembic async migration environment и initial migration для btc_candles и thorchain_pool_snapshots.
2. Docker Compose теперь запускает одноразовый migrate service после healthcheck PostgreSQL. API и collector стартуют только после успешного завершения миграции.
3. Убран production create_all на старте API/collector. SQLite create_all оставлен для локальных тестов; PostgreSQL schema changes идут через Alembic.
4. Разделены /health (liveness) и /ready (проверяет SELECT 1 и наличие обязательных таблиц). /v1/system/status теперь возвращает storage ready/degraded по фактической проверке базы.
5. PostgreSQL integration test выполняет alembic upgrade head перед проверкой persistence.
6. Добавлены scripts/backup_postgres.sh и scripts/restore_postgres.sh, а также docs/DISASTER_RECOVERY_RUNBOOK.md. Backup требует age encryption и обязательную проверку удалённой копии через rclone; restore требует явного подтверждения целевой базы.
7. CI проверяет синтаксис shell scripts.

### Проверка
GitHub Actions run 50067422019 завершился успешно: 15 passed, 1 warning; Ruff passed; Compose config validation passed; миграционный контейнер завершился; API и collector стартовали; /health и /ready вернули успех; /v1/system/status показал storage=ready.

В процессе исправлены ошибки, найденные CI: неверное вычисление storage_status, PostgreSQL integration test использовал старый create_all path, а Dockerfile имел ошибочно записанный перенос строки. Финальный run 50067422019 прошёл после исправлений.

### Ограничения
Backup/restore scripts пока только добавлены и проверяются на синтаксис. Они ещё не выполнялись на настоящем облачном хранилище и не проходили изолированный restore drill. GitLab mirror, off-site remote, production host, external monitoring и измеренные RPO/RTO пока отсутствуют.

### Коммиты
- Alembic migration environment: 4ebc9acbff5eb5f456aa27fb21999ef210d5706f
- Initial DB migration: 6faa15713ce41b6310776c444b4412c20cdf267b
- Dockerfile correction: 19c842eaceb33176f42d1d7e079d18003ccbbf7c
- Encrypted backup script: 3a6a6f9c5642f8a67167c2e8a1af398a60dd7dd1
- Restore script: 520d80b6dfdb73e64805d0237bc446705b56869e
- Disaster recovery runbook: 7f815bdc340c57c068ad12b5e3c56c1ba5a9d2c6
- Master plan update: fb6cfd986b2393bf92ef93de25943c541f70f90e

### Следующий этап
Проверить синтаксис backup/restore scripts в CI, затем добавить контроль свежести и пропусков данных, heartbeat/watchdog сборщика и внешние аварийные уведомления. После настройки реального off-site remote выполнить backup и восстановление в изолированную PostgreSQL базу с фиксацией времени и целостности.
## 2026-12-17 — Heartbeat, data-quality controls and CI backup/restore drill

### Пользователь
продолжай

### Реализация
- Добавлена таблица service_heartbeats и Alembic migration 0002. Collector пишет startup heartbeat, last heartbeat, last successful cycle, status и bounded error field.
- /v1/system/status показывает collector status, last_heartbeat_at, age_seconds, last_success_at и last_error. Возраст heartbeat более 180 секунд маркируется stale; отсутствие записи отображается unknown.
- Collector записывает per-source status. Ошибки источника или записи в БД дают degraded state; процесс продолжает попытки по следующему циклу.
- Binance и THORChain клиенты получили bounded retries для transport errors, HTTP 429 и 5xx с exponential backoff, jitter и Retry-After.
- BTC candles endpoint показывает data_quality: healthy/stale/gaps_detected/no_data, age_seconds, max_age_seconds и gap_count. Cached fallback явно считается stale.
- Добавлены тесты на retry, устаревшие BTC свечи и пропуски исторических интервалов.
- В CI добавлен end-to-end backup/restore тест: PostgreSQL 16 custom dump, age encryption, локальный rclone destination, проверка копии, восстановление в отдельную БД, проверка строк и Alembic revision.
- Compose smoke test теперь подтверждает, что collector остаётся running и записал heartbeat в PostgreSQL.

### Проверенные результаты
GitHub Actions run 50070634559 завершился успешно: **20 passed, 1 warning**, Ruff passed, bash -n для backup/restore scripts passed, encrypted backup/restore passed, Compose configuration passed, полный Compose build/start smoke test passed.
Backup/restore run подтверждает CI-сценарий на ephemeral PostgreSQL 16 и local rclone filesystem remote. Это не production cloud backup и не проверка реального внешнего хранилища.
Во время CI внешнее разрешение DNS для THORChain было недоступно; collector сообщил degraded, сохранил ошибку в heartbeat и не выдавал ложный healthy. В другом запуске heartbeat был в состоянии starting, так как цикл сбора ещё не успел завершиться до завершения smoke test.

### Исправленные по результатам CI проблемы
- Исправлена миграция 0002: Alembic требует атрибут down_revision.
- Backup script создаёт remote directory перед загрузкой и сравнивает содержимое директорий через rclone check.
- CI использует PostgreSQL 16 client tools, соответствующие тестовому серверу; несовместимость pg_dump/pg_restore более новой версии с сервером 16 выявлена и устранена.
- CI контейнеры PostgreSQL-клиентов монтируют временную директорию runner, чтобы pg_restore --list мог проверить dump-файл.

### Последние обновления документации
- Reliability plan: e3a0455398a790f01cabed07bff6504b7f1fcf1c
- Master plan: 2e2efb92446e7e8c94e89d713548ea27bbcf7fae
- README: 2de2d26bce77c54feca8d4df5735f1cce11c99e0
- Этот транскрипт дополняется текущим блоком и будет прочитан обратно после записи.

### Что ещё не готово
- Реальный off-site provider/rclone remote не настроен, production host отсутствует.
- Внешний мониторинг heartbeat и аварийные уведомления ещё не подключены.
- Реальный scheduled backup и restore drill с облачного remote не выполнялись; RPO/RTO не измерены.
- Нет multi-host failover, load/security review и production SLO.

### Следующий порядок
1. Подключить внешний мониторинг и оповещения о stale/degraded collector/provider/DB.
2. Добавить независимый watchdog и тест зависшего collector процесса.
3. Настроить настоящий отдельный off-site storage и GitLab mirror, когда пользователь предоставит адрес/доступ.
4. Провести восстановление с off-site копии в отдельную БД и зафиксировать измеренные RPO/RTO.
5. Затем переходить к расширенной news intelligence и deterministic Capital Protection с fault-injection тестами.
### Финальная фиксация документации
- README исправлен: run 50063829953 действительно имел 15 passed, а не 20; актуальный run 50070634559 имеет 20 passed. README commit: 851ae9a086a5a5f36b71ccc1a2c89c5838d0aaa8.
- Disaster recovery runbook дополнен доказательством CI backup/restore test: da334a62f1e9749b5893c7c29fbc208a8f815b47.
- Read-back выполнен для README, disaster recovery runbook, reliability plan, master plan и transcript.

## 2026-12-17 — Independent watchdog and Telegram operational alerts

### Пользователь
да,продолжай,не забывай также обновлять файл диалога со мной

### Продолжение работы
- Повторно проверен GitHub Actions run 50071328201 (run 125): статус `completed`, conclusion `success`. Документационный workflow завершился успешно.
- Добавлен `src/bot/watchdog.py`: отдельный процесс опрашивает `/ready` и `/v1/system/status`, проверяет готовность API/БД и heartbeat collector; сбой API, degraded storage, неизвестный/зависший/устаревший collector превращаются в явные faults.
- Добавлен Telegram notifier на Bot API. Оповещения отправляются только если заданы оба параметра `TELEGRAM_BOT_TOKEN` и `TELEGRAM_CHAT_ID`; URL с токеном не попадает в логи.
- Добавлен AlertManager: одинаковый непрерывный fault не спамит каждую итерацию; при восстановлении отправляется recovery notification.
- Добавлены `tests/test_watchdog.py`: fault detection, unknown heartbeat, недоступность API, healthy response, deduplication и recovery.
- Docker Compose дополнен отдельным сервисом watchdog, который ждёт готовности API. Добавлена настройка `WATCHDOG_INTERVAL_SECONDS` (default 30s) и документирование Telegram environment variables.
- CI smoke-test расширен проверкой, что watchdog контейнер остаётся running.
- Добавлен `docs/OPERATIONS_WATCHDOG.md`, README обновлён со схемой запуска и ограничениями.

### Важные ограничения и честный статус
Watchdog является отдельным процессом/контейнером, но пока работает на том же хосте и в той же Compose-среде. Он может сообщить о падении API, пока хост и сеть живы, но не способен оповестить о полном отказе самого хоста/интернета. Это ещё не полноценный внешний мониторинг от независимого провайдера. Watchdog также не перезапускает зависший collector и не выполняет торговых действий. Telegram delivery не проверялась на реальном bot/chat, так как пользовательские credentials не подключены.
Новый код, tests и Compose CI smoke-test добавлены, но на момент этой записи результаты нового workflow ещё ожидаются. Нельзя считать реализацию проверенной CI до завершения этого запуска.

### Коммиты текущего этапа
- Watchdog implementation: 087f29111874ce648f0c2542c4f72ffe4c788822
- Watchdog tests: 22bf646bd508ad5e0551c67ccc197164a0609979
- Compose watchdog service: 4c03ed7ecd4fa7525351a3eacfac22e59d3f49a6
- Watchdog env config: 3c285617fd9770e38d171abaffe7b9653f422c7b
- Compose CI smoke check: 58574d26818ec7020b67cb60c02e464d7a799026
- Watchdog operations guide: b79b2cf5ca5da9402424861ab4a9b41302e92709
- README watchdog integration: 9ebf791c936a468230a61f9ccc92ab5a02d478ff

### Следующие шаги
1. Дождаться CI, исправить обнаруженные проблемы, повторно проверить полный Compose smoke-test и перечитать обновлённый transcript.
2. Добавить мониторинг свежести BTC и THORChain данных непосредственно в watchdog status contract, чтобы не ограничиваться только heartbeat.
3. Реализовать deterministic Capital Protection engine: data-quality gate, volatility/liquidity/depeg/protocol incident triggers, proposal-only pause/reduce exposure, latched kill switch и audit trail с fault-injection tests.
4. После подключения независимого хостинга/внешнего провайдера добавить внешний uptime monitor и alert-on-silence.
5. Настроить GitLab mirror и отдельное off-site backup storage, когда будет предоставлена ссылка/доступ.


## 2026-12-17 — Market-data freshness added to watchdog contract

### Продолжение реализации
- В `MarketStore` добавлены запросы последнего BTC 1m candle и последнего текущего THORChain pool snapshot.
- `/v1/system/status` теперь дополнительно возвращает `market_data.bitcoin_1m` и `market_data.thorchain_pools` с состоянием `healthy/stale/unknown/unavailable`, возрастом и timestamp последнего наблюдения.
- Порог stale для обеих operational feeds сейчас 180 секунд. Отсутствие хотя бы одной первой записи считается `unknown`, а не healthy.
- Watchdog расширен: оповещает не только о collector heartbeat, но и об устаревших/отсутствующих BTC и THORChain observations.
- Добавлен API test на отсутствие данных и на stale BTC vs fresh THORChain snapshot; обновлены watchdog tests, runbook и README.
- Read-back выполнен для кода watchdog/API/tests и обновлённых документов.

### Новые коммиты
- Storage latest observation queries: acbe62e89a91a11820450b86befc5b39e01e8158
- API market data freshness status: b9921872c79b0ab999c4830c98e76b22abf47cc7
- Watchdog feed freshness checks: 196f7a47695144f282ee9d51b39737cb4ad09d9e
- Watchdog tests update: 36a8a6736f56c71f53f26eac88752bdfac520178
- API tests: 1c969917713a9bd58b60f126ed61cba1a05222e4
- Operations guide: 027af70524852a2b9dc9c633df9e29b5206f12b2
- README: a392e458c552a122a4ef2f6726b34e75f37d598a

### Проверка
На момент этой записи полный CI для новых watchdog/freshness commits ещё ожидается. Run 50071328201 (run 125) был ранее проверен как success, но он не включает эти изменения. До нового успешного run нельзя заявлять, что текущий watchdog integration прошёл CI.


## 2026-12-17 — First deterministic Capital Protection engine

### Реализация
- Добавлен `src/bot/protection.py`: чистый детерминированный engine с четырьмя результатами: allow new risk, pause new risk, reduce exposure review, global kill switch.
- Условия включают свежесть/качество BTC и THORChain feed, состояние collector, быстрые движения BTC, часовую волатильность, падение глубины пула, stablecoin depeg, oracle divergence, концентрацию exposure и protocol incident.
- Критические события latch-ят global kill switch. Он остаётся активным после исчезновения события и требует явного manual approval для reset; reset запрещён при сохраняющемся критическом событии.
- Любое решение имеет `execution_authorized=false`. Engine не торгует, не подписывает транзакции и не закрывает позиции. Reduce exposure — только запрос на ручную проверку.
- Добавлены параметризованные fault-injection tests для feed failures, stale snapshot, volatility, BTC gap, liquidity shock, depeg, oracle divergence, exposure concentration, protocol incident, latch/reset.
- Добавлен `docs/CAPITAL_PROTECTION_ENGINE.md` с thresholds, test coverage и границами интеграции; README обновлён.

### Важные инженерные оговорки
Default thresholds — инженерные placeholders, а не статистически откалиброванные параметры. Engine пока не подключён к реальным портфельным остаткам, live market signals, protocol incident feed, portal risk cockpit или Telegram. Нельзя считать, что он уже защищает реальный капитал. Следующий этап — адаптеры с provenance, audit trail, отображение risk state в портале, историческая калибровка и дополнительные fault-injection tests.
### CI
- Run 50073375939 (run 136) завершился failure на двух watchdog tests: тесты ещё не содержали новую `market_data` часть status contract. Это несовпадение тестовых фикстур с только что расширенным контрактом, а не сбой runtime/Compose.
- Следующие коммиты обновили fixtures/assertions и добавили API freshness test. Runs 137–141 и новые runs на момент записи ещё выполняются; итоговый успешный workflow для текущего набора изменений пока не подтверждён.

### Коммиты Capital Protection
- Engine: 0c33f06bbd945e09b1e6b20130ca8a80e153de14
- Tests: c8889570a4a5d4e2c1c23b28d0014375e70f3c8c
- Documentation: fcb1a7c193235f811d98596ff08722c2f9583b55
- README: fd06b441e2d52bf625bfe5e0e01d863696ba1a99


## 2026-12-17 — CI verification update after watchdog and protection work

### Watchdog / data freshness — verified
- GitHub Actions run 50073514250 (run 141, commit 5678712dc0f29261fdd51b45479c89a482a679b4) completed with `success`.
- Full workflow stages passed: pytest, Ruff, shell syntax, encrypted PostgreSQL backup/isolated restore, Compose configuration and full Compose startup smoke-test.
- Test result from job log: **26 passed, 1 warning**.
- This run covers watchdog health assessment, Telegram alert deduplication/recovery logic, API/DB readiness, collector heartbeat, BTC 1m freshness and THORChain pool snapshot freshness.

### Capital Protection — partial CI result
- Run 50073773610 (run 143, commit c8889570a4a5d4e2c1c23b28d0014375e70f3c8c) has completed pytest, Ruff, shell syntax, encrypted backup/restore and Compose config successfully at the time of this note.
- Full Compose build/start smoke-test was still in progress when checked. Therefore the protection engine's full end-to-end CI status remains pending until this run or a later run reaches conclusion `success`.
- The earlier run 50073375939 failure was due to tests not yet updated for the new market_data status fields; corrected commits are included in run 141 and it passed all 26 tests.

### Transcript maintenance
This update supersedes the earlier note that runs 137–141 were still executing: run 141 is now verified successful. The protection module remains a proposal-only library with placeholder thresholds and is not connected to live portfolio or execution systems.


## 2026-12-17 — Capital Protection CI completed successfully

- GitHub Actions run 50073773610 (run 143), head commit c8889570a4a5d4e2c1c23b28d0014375e70f3c8c, completed with conclusion `success`.
- Test summary from job logs: **44 passed, 1 warning**.
- Ruff passed; backup/restore encryption and isolated restore passed; Compose config validation passed; full Compose build/start smoke-test passed.
- This is the first fully green CI result including the deterministic Capital Protection engine and its fault-injection tests. It does not mean the risk module is calibrated or connected to live feeds/portfolio data.
- README and `docs/CAPITAL_PROTECTION_ENGINE.md` were updated with this evidence. Previous note that the latest watchdog integration was awaiting CI is superseded.


## 2026-12-17 — Multi-source crypto news ingestion MVP

### Реализация
- Добавлен `src/bot/news.py`: RSS/Atom parser, concurrent fetch с ограничением параллелизма, per-source error isolation, timestamp normalization, canonical URL, duplicate headline fingerprint, tags, keyword triage и severity hints.
- Добавлен registry `config/news_sources.yaml` с семью источниками: CoinDesk, Cointelegraph, The Block, Decrypt, THORChain Blog, Bitcoin Core и Ethereum Foundation.
- Для THORChain Blog использован RSS endpoint, опубликованный на официальном сайте THORChain; media feed URLs сверены с актуальными RSS-каталогами.
- Добавлены XML safety boundaries: 3 MB payload limit, reject DTD/entity declarations, reject cross-domain redirects.
- Добавлена SQLAlchemy модель `news_articles`, storage upsert/query, Alembic migration `0003_news_articles`.
- Collector опрашивает news feeds каждые 300 секунд по умолчанию, сохраняет публикации и пишет отдельный `news_collector` heartbeat. Ошибки отдельных источников дают degraded state.
- API: `GET /v1/news/latest` с limit, severity, tag filters; `/v1/system/status` показывает news collector status; watchdog также отслеживает его состояние.
- Compose/CI обновлены: конфигурация cadence, проверка heartbeat news collector, backup/restore проверяет Alembic revision `0003_news_articles`.
- Добавлены parser, Atom/RSS, URL, dedup, timestamp, security triage, DTD, redirect, source failure, storage, API tests. Добавлен `docs/NEWS_INTELLIGENCE_PIPELINE.md`.

### Важные ограничения
- Severity/impact scoring — keyword heuristics, не AI fact-checking, не прогноз и не торговый сигнал.
- Source trust_tier — provenance metadata, а не гарантия достоверности.
- Пока нет cross-publisher clustering, multilingual NLP, article corroboration, social feeds, exchange status APIs, on-chain alert adapters, portal news UI или Telegram high-severity routing.
- Публикуются только короткие summaries и ссылки; для коммерческого использования RSS headlines/content/image rights требуется отдельная проверка условий каждого издателя.
- Feed polling не может обещать coverage «всех источников»; registry расширяется постепенно и мониторится по source-level errors.

### CI — найденная проблема и исправление
- Первые CI runs 161–169 падали при сборе тестов из-за синтаксической ошибки в return annotation `_decimal` в `storage.py` (неверный перенос строки при добавлении NewsArticle). Ошибка исправлена в commit `438cce67a4c499f1d5ce5b93c940e24486738fc4`.
- Дополнительно поправлен cross-domain redirect test, чтобы mock server возвращал конечный ответ после redirect.
- На момент записи runs 170 и 171 ещё выполнялись. Успешная проверка миграции, API, collector, parser и Compose integration пока не подтверждена; нужно дождаться green workflow и устранить оставшиеся ошибки.

### Коммиты новостного этапа
- News parser/aggregator: 5d4ea3f7d58215449a32cc278a67a76d1b19a6d1
- News tests: 202b5453a14089a77c50cc989b66aa274d985456
- Source registry: 5c8cb4ec5936e265a71d0a96b1984b1804281419
- News persistence and migration: commits recorded in GitHub branch `foundation/modular-bot`
- XML/redirect hardening: 21c807cb1a87f568a3746d660fabc52e451a8cce
- Redirect test fix: 2fac666f2dab1a24b520a9c2ec6c0f033a870cb8
- News pipeline guide: fc8e18f9d74191e38f3da4e8883900becd78940f


## 2026-12-17 — News ingestion backend verified; portal news feed UI added

### CI verification
- GitHub Actions run 50075316770 (run 176): **53 passed, 1 warning**, full workflow success including PostgreSQL, encrypted backup/restore, Docker Compose config and full Compose smoke-test.
- GitHub Actions run 50075359170 (run 178): **54 passed, 1 warning**, full workflow success including Ruff, shell syntax, encrypted backup/restore, Compose config and full Compose build/start smoke-test. This includes the corrected HTTPX redirect validation and ticker token-boundary logic.
- The news registry file is copied into the Docker image; Compose smoke test confirms the `news_collector` heartbeat is persisted.
- Run 178 verifies RSS/Atom parser, source failure isolation, DTD/redirect safeguards, news persistence, API, Alembic revision 0003 and news collector startup.

### Portal UI
- Enabled the Новости navigation item.
- Added a multi-source news panel and summary metric; it loads `/v1/news/latest`.
- Each article displays severity label, source and trust tier, timestamp quality, summary, tags and the heuristic impact score; links open the original publisher.
- All article text is rendered through DOM `textContent`, not HTML interpolation.
- Added responsive news-feed styles.
- Added homepage/API test assertions for the news section and news endpoint script.
- Added CI Node syntax check for the portal JavaScript.

### Remaining limitations
News UI and final JavaScript syntax-check changes are newer than run 178 and are awaiting their own latest CI runs. Cross-publisher clustering, full source credibility calibration, historical event studies, AI-assisted fact-checking, Telegram high-severity news routing and automated protective proposals remain unfinished. The 54-test result applies to backend news ingestion before the final UI/Node-check commits.


## 2026-12-17 — Grouped high-priority news alerts to Telegram

### Implementation
- Extracted reusable `src/bot/notifications.py` Telegram Bot API client. It validates Telegram's `ok` response, returns delivery success/failure, supports injected HTTP transport for tests, truncates oversized messages and never logs the bot-token URL.
- Watchdog now reuses the shared notifier.
- Added Alembic migration `0004_news_alert_delivery` and `news_articles.alerted_at`.
- Storage selects unalerted `critical_review` and `high_review` articles fetched within the last 24 hours; successful delivery is marked only after Telegram returns `ok=true`. Failed deliveries remain pending and can retry on a later collection cycle.
- Collector groups identical normalized headline fingerprints across sources and sends one message with publisher names and up to three original links. Message clearly says keyword score is not probability and alert is not a trading instruction.
- Telegram credentials are passed to collector from environment in Compose; no credentials are committed. If credentials are absent, news ingestion and portal feed continue without Telegram alerts.
- API exposes `alerted` state on news items.
- Tests added for notifier success/rejection/no credentials, alert grouping, retry on delivery failure, and storage delivery persistence.

### Boundaries
- Telegram delivery has only mock-transport tests; no real bot/chat credentials were supplied, so end-to-end live Telegram delivery is not verified.
- News severity remains deterministic keyword triage. No automatic order, position reduction, wallet signing or kill-switch change is triggered by news.
- News alerts are limited to high/critical heuristic labels and a 24-hour fetch window. They are not a guarantee of detecting all incidents.

### CI status
The latest backend news run 50075359170 (run 178) passed with 54 tests, full backup/restore and Compose smoke. Migration 0004 and Telegram alert tests were added afterward; current CI runs 193–200 are pending or have failed on intermediate commits while the new changes are being integrated. Final green status for the Telegram alert milestone is not yet confirmed.


## 2026-12-17 — Telegram news alerts and persistence passed full CI

- GitHub Actions run 50076320246 (run 200), commit 7a69dca4293827801e41c497b54c24cac46836aa, completed with conclusion `success`.
- Test summary: **61 passed, 1 warning**.
- Full workflow passed: pytest (SQLite + PostgreSQL), Ruff, shell syntax, Node JavaScript syntax, encrypted PostgreSQL backup/isolated restore, Compose configuration and full Compose build/start smoke-test.
- This run validates the new `0004_news_alert_delivery` migration, persisted `alerted_at`, Telegram notifier mock tests, grouping duplicate headlines across sources, marking delivery only after Telegram confirms, retaining failed sends for retry, and Compose passing credentials to collector via environment.
- No real Telegram bot/chat credentials were provided. Mock transport tests verify protocol behavior, but real delivery is not claimed.
- README and news pipeline guide now record run 200.
- A subsequent fix improves retry behavior for watchdog operational alerts if Telegram delivery fails. It is being tested separately; run 200 predates that small watchdog retry refinement.


## 2026-12-17 — Final Telegram/watchdog retry integration passed CI

- GitHub Actions run 50076636600 (run 208), head commit 58a58af108d4caad631885a4cfaf8fe61f16fd42, completed with conclusion `success`.
- Test summary: **63 passed, 1 warning**.
- Every workflow stage passed: SQLite/PostgreSQL tests, Ruff, bash syntax, Node syntax for portal JavaScript, encrypted PostgreSQL backup and isolated restore, Compose configuration, full Docker Compose build/start smoke-test and cleanup.
- This run includes the shared Telegram notifier, news alert grouping and persisted delivery state, mock tests for Telegram success/rejection/no credentials, and watchdog retry logic that keeps an operational fault active until Telegram confirms delivery.
- No live Telegram credentials were configured; real bot/chat delivery remains unverified. Mock transport tests are the available evidence.
- README, news pipeline guide and watchdog operations guide were updated with run 208 evidence. The transcript was re-read after update.



## 2026-12-17 — Продолжение разработки и текущий статус

### Пользователь
да,продолжай,не забывай также обновлять файл диалога со  мной

### Пользователь
как продвижение?

### Ассистент
Проверено состояние проекта в GitHub, рабочая ветка `foundation/modular-bot`, репозиторий `russer111/test-connection`. Подтверждено, что файл README и документация уже содержат более поздние результаты, чем ранее использованная краткая сводка.

### Подтверждённое состояние по репозиторию
- Последний полностью проверенный CI milestone, зафиксированный в README и `docs/OPERATIONS_WATCHDOG.md`: GitHub Actions run `50076636600` (run 208), success.
- Job steps: все этапы завершены успешно — тесты SQLite/PostgreSQL, Ruff, bash syntax, Node syntax портального JavaScript, encrypted PostgreSQL backup + isolated restore, Docker Compose config и полный Compose build/start smoke-test.
- Документированный результат тестов: **63 passed, 1 warning**.
- Реализован watchdog как отдельный процесс/контейнер: проверяет readiness API/БД, collector heartbeat, свежесть BTC и THORChain данных; дедуплицирует повторные сбои, отправляет recovery alert и повторяет Telegram delivery до подтверждения.
- Реализован multi-source RSS/Atom ingestion MVP, хранение новостей, API `/v1/news/latest`, портал feed и группировка high/critical keyword alerts в Telegram с фиксацией подтверждённой доставки.
- Реализован детерминированный Capital Protection engine как отдельная тестируемая библиотека с fail-closed правилами, pause/review/global kill-switch latch и ручным reset. Он пока не подключён к живому портфелю и рыночным сигналам.
- Документы по watchdog и Capital Protection прочитаны из GitHub. Они прямо фиксируют ограничения: нет внешнего независимого мониторинга с другого хоста, реальная доставка Telegram не проверена без пользовательских credentials, risk thresholds — инженерные заглушки, не калиброванные на исторических данных.
- README указывает, что APK и production deployment пока не готовы; live trading и wallet signing не реализованы.

### Следующие инженерные приоритеты
1. Сформировать версионированный risk snapshot из фактических BTC/THORChain наблюдений с timestamp, freshness и provenance.
2. Подключить Capital Protection к этим данным в режиме observe-only; сохранять каждое решение и его входные данные в audit log.
3. Вывести состояние риска и причины блокировок в портал; отдельно покрыть тестами stale/conflicting data и отказ источников.
4. Добавить независимый внешний uptime monitor с другого провайдера/хоста.
5. После этого продолжать historical replay/calibration, расширять новостную проверку и готовить Android/PWA упаковку.
6. Подключить реального Telegram-бота только после того, как пользователь безопасно предоставит credentials через deployment secrets, не через GitHub-файлы/чат.

### Архивирование
Это обновление добавлено в `docs/CHAT_TRANSCRIPT.md` в ветке `foundation/modular-bot`. После записи требуется read-back и проверка наличия этой секции.


## 2026-12-17 — Первый контракт входных данных Capital Protection

### Выполненная реализация
- Добавлен `src/bot/risk_snapshot.py`: версионированный контракт snapshot schema `1.0`, который показывает полноту и свежесть входов Capital Protection.
- Добавлен API endpoint `GET /v1/protection/inputs`.
- Endpoint читает фактическую свежесть последней BTC 1m свечи, последнего THORChain pool snapshot и heartbeat market collector из БД.
- Для отсутствующих, устаревших, degraded/unknown и future-dated источников состояние fail-closed. Отдельно проверяется, что timestamp из будущего не принимается за свежие данные.
- Явно перечислены ещё не подключённые показатели: portfolio exposure/NAV, stablecoin depeg/reserves, oracle divergence, protocol incident feed, realized volatility/5m BTC move, pool liquidity change over time.
- В контракте `new_risk_allowed=false` и `execution_authorized=false` остаются неизменными даже при полной формальной полноте полей: полный набор входов означает только `ready_for_manual_review`, не разрешение на риск или сделку.
- Добавлены unit/API tests для неполного набора, unhealthy inputs, будущих timestamp и отсутствия торговой авторизации.
- README и `docs/CAPITAL_PROTECTION_ENGINE.md` дополнены описанием endpoint и ограничений.

### GitHub commits
- `136a69d457fb7a604450f6979e82dccd5b271ad8` — risk snapshot contract.
- `17b6c6b78483d40c7bee99d9f355ce30a7872708` — tests for contract.
- `930052d1c80eca45d3e076a87b5b7c391219a328` — API endpoint.
- `a535b0cd2fcbee1835e521789070ef8195437a59` — README.
- `9d0608a702c88df7946519516fd19448dffc340e` — API endpoint test.
- `519bab88227d2eb2976c0f3616043040485e9a6b` and `45d714146005967cb37c7b5dfa3d790965af665f` — future-dated observation rejection and helper refactor.
- `3e47b0bbdfa8f421830dea8940aa7f74eb6a2e3a` — future timestamp test.
- `b99e3a4b198eb461208d065e578464d9df5c4d22` — Capital Protection documentation.

### CI status на момент записи
GitHub Actions run `50077913962` (run 225), связанный с кодовым commit `3e47b0bbdfa8f421830dea8940aa7f74eb6a2e3a`, обнаружен и выполняется. Итог тестов и полного workflow пока не подтверждён; нельзя считать milestone завершённым до получения conclusion `success`.

### Ограничения
Это первый read-only input-coverage slice, а не полноценное подключение Capital Protection к портфелю. Решения пока не сохраняются как audit events; исторические вычисления волатильности и ликвидности, stablecoin/oracle/incident adapters и portfolio integration ещё впереди. Live trading и wallet signing остаются выключенными.


## 2026-12-17 — Capital Protection input contract passed CI; dashboard panel added

### CI result for backend contract
- GitHub Actions run `50077913962` (run 225) completed with conclusion `success`.
- **68 passed, 1 warning**.
- Passed: SQLite/PostgreSQL test suite, Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup and isolated restore, Docker Compose config validation, full Compose build/start smoke-test.
- Logs show the THORChain provider was DNS-unavailable in the CI environment; the collector correctly reported `degraded` rather than claiming healthy. BTC and news collector heartbeats were present. This is an intentional fail-safe behavior, not a successful THORChain live-connectivity check.

### Portal UI integration
- Capital Protection navigation is now enabled.
- Replaced the placeholder panel with a live data-coverage panel calling `/v1/protection/inputs`.
- Panel displays blocked state, unhealthy/unknown source count, missing metric groups and explicit no-risk/no-execution authorization.
- Missing input names are rendered via DOM text nodes, not HTML interpolation.
- If the endpoint fails, the UI explicitly shows protection data unavailable and treats risk as blocked.
- CSS and API/UI test assertions were updated.

### UI-related commits and CI
- `a2df7f972ef258067ad1b831409129af169e5bac` — dashboard protection panel.
- `6b235b89221b149250678db28802f96d43c3a35e` — dashboard endpoint fetch and fail-closed display.
- `add00d23e43e9e984cae1967191d0a55cabd7ebe` — styles.
- `7317a976ccfead62ea7e0c46358db17df7066b21` — UI/API test assertions.
- `8022d6fcb0c18af64aff1cce8230305904101c8e` — enabled Capital Protection navigation.
- GitHub Actions runs `50078299892` (run 231) and `50078353929` (run 232) were detected as in progress. Their final results must be checked before declaring the UI milestone green.

### Boundary
The portal now visualizes the coverage gate, but it does not yet show a portfolio-level risk score or persisted protection decisions. No capital is managed and no transactions are executed.


## 2026-12-17 — UI smoke tests passed; protection audit history implemented

### Previous UI milestone final verification
The two GitHub Actions runs that were still pending in the prior entry have now both completed successfully:
- `50078299892` (run 231): success.
- `50078353929` (run 232): success.
Both completed tests, Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup/isolated restore, Compose validation and full Compose build/start smoke-test.

### New implementation: persisted Capital Protection audit trail
- Added SQLAlchemy model `ProtectionAuditEvent` and table `protection_audit_events`.
- Added Alembic migration `0004_protection_audit_events`, chained after `0003_news_articles`.
- Added canonical SHA-256 snapshot fingerprint. It excludes only `generated_at`, so repeated polling with unchanged source observations is deduplicated; a changed observation yields a new audit event.
- Added `MarketStore.record_protection_snapshot()` and `get_protection_events()`.
- `GET /v1/protection/inputs` now persists the current input snapshot and returns `audit_event_id`. If audit persistence fails, API responds HTTP 503 rather than silently presenting an unrecorded assessment.
- Added `GET /v1/protection/events?limit=50` for persisted snapshot history.
- Updated readiness schema checks to require the audit table.
- Added SQLite storage tests for persistence/deduplication and API tests for audit event retrieval and fail-closed authorization fields.
- Updated `docs/CAPITAL_PROTECTION_ENGINE.md` and README with the schema, endpoint and limitations.

### Relevant commits
- `b1261333cc683b7a4e2fc6da5f475cd74a14de55` — audit model and storage.
- `987152578e43e8c0d5e21f41ade13df4fc1f774f` — audit API endpoints.
- `47e8ef44f458b0abd182d828261fd6c3ae76134b` — Alembic migration 0004.
- `9106ce8636ec36eb846e2c14eb43c7a8ebc3edd1` — storage audit tests.
- `90afb641d8870b80773109b3a69dd6efe1ddec56` — API audit tests.
- `34c386939789b16e05cc5da323a1f1a8d4244d7f` — Capital Protection audit documentation.
- `53eb7a6854bbf7e751fb62ba2dd10d56221cbc99` — README endpoint documentation.

### CI state for the audit implementation
GitHub Actions run `50079177222` (run 238), triggered by API audit test commit `90afb641d8870b80773109b3a69dd6efe1ddec56`, was in progress when this transcript entry was written. Do not mark the audit milestone fully green until the workflow conclusion is confirmed as `success`.

### Security and product boundary
This is an application-level append-only history, not a tamper-proof ledger: database administrators can still alter rows. Production hardening still needs restricted DB roles, external immutable/WORM retention, access logging and verified independent backups. This audit trail records input snapshots, not portfolio actions or executed transactions. Trading and wallet signing remain disabled.


### CI failure analysis and migration-chain correction
- Run `50079177222` (run 238) failed at PostgreSQL integration: Alembic reported multiple heads. Result: 69 passed, 1 failed, 1 warning; remaining workflow stages were skipped.
- Root cause: an existing migration `0004_news_alert_delivery` had been overlooked. The new protection migration was initially declared as another child of `0003_news_articles`, creating two Alembic heads.
- Corrected the protection migration revision identifier to `0005_protection_audit_events` and its `down_revision` to `0004_news_alert_delivery`. The migration file remains `0004_protection_audit_events.py`; Alembic revision IDs and file names are independent.
- Fix commit: `9bf23c12a3a2a470c1d72868f4119da4c0bfb7b5`.
- The corrected chain still requires a fresh PostgreSQL CI success before the audit milestone can be marked green.


## 2026-12-17 — BTC volatility and THORChain liquidity metrics integrated

### Implemented
- Added `calculate_btc_risk_metrics()`: six consecutive *closed* BTCUSDT 1-minute candles, five-minute percentage move, and five-minute realized volatility using the square root of summed squared log returns.
- Added strict handling for insufficient closed candles, one-minute gaps, stale/future latest close timestamps and non-positive prices. An in-progress Binance candle is excluded rather than mistaken for a closed observation.
- Added `calculate_pool_liquidity_change()`: percentage change between the latest two THORChain pool USD liquidity observations, including elapsed time and latest observation freshness.
- `GET /v1/protection/inputs` now fetches up to eight 1-minute BTC candles (to allow for the current unclosed bar), selects the latest closed candle for freshness and includes both derived metric groups in the versioned snapshot.
- The two metric groups are removed from `missing_inputs` only when their calculations are healthy. Unknown/stale/gapped observations remain blocking.
- Added tests for BTC five-minute move/realized volatility, candle gaps, pool liquidity percentage change and insufficient pool history.
- Updated Capital Protection documentation with formulas, requirements and explicit warning that these short-window metrics are descriptive and not calibrated risk limits.

### CI failures observed and corrections
- Run `50079903848` (run 252) failed only in the backup/restore verification because the workflow still expected the previous Alembic head `0004_news_alert_delivery`. Updated expected restored revision to `0005_protection_audit_events`.
- Run `50080053261` (run 256) reached tests but included an early BTC test fixture whose last candle was still future-dated; this correctly triggered the closed-candle gate.
- Run `50080120616` (run 257) had 73 passed and one failed: the gap fixture still had a future close timestamp, so it was classified as insufficient closed candles before the gap assertion. The fixture was corrected.
- Run `50080253300` (run 258) was based on an earlier commit before the final fixture correction and also failed during tests.
- Run `50080276741` (run 261) was still in progress at the time of this entry.
- Final fixture correction commit: `37725ba92fa0617e0d6dc51680dec9b12f0f3bb5`. Subsequent CI must be checked before declaring this calculation slice green.

### Migration chain
- The protection audit migration is now file `migrations/versions/0005_protection_audit_events.py`, revision `0005_protection_audit_events`, after `0004_news_alert_delivery`.
- CI restore verification now checks that exact revision.


### Successful CI milestone for the market-metric slice
- GitHub Actions run `50080375110` (run 262) completed successfully.
- **74 passed, 1 warning**.
- Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup and isolated restore, Compose configuration, full Docker Compose build/start smoke-test all passed.
- This run tested commit `37725ba92fa0617e0d6dc51680dec9b12f0f3bb5`, including the corrected closed-candle test fixtures and the revised Alembic chain.
- The later refinements described below were committed after run 262 and require their own fresh CI run.

### Dashboard and audit hardening follow-up
- Capital Protection dashboard now displays BTC five-minute move/realized volatility and THORChain pool liquidity percentage change when healthy observations are available; unavailable or stale metrics remain visibly unavailable.
- UI assertions now verify the metrics container and metric rendering code.
- Audit snapshot deduplication now ignores volatile `age_seconds` counters as well as generation timestamp, but still includes source observation timestamps, values and health status. This avoids creating a new event on every dashboard poll when the underlying observations have not changed.
- Concurrent duplicate snapshot inserts are handled by re-reading the row after a unique-fingerprint race.
- README updated: volatility/liquidity metrics are implemented when history is sufficient; portfolio exposure, stablecoin, oracle and incident adapters remain outstanding.
- Follow-up commits: `71e27a0af69ccb1816756553197f359976c17e76` (concurrent audit dedup), `60b5297e0e7d01b0a2e2fdd1721691e7f73e4f70` (stable fingerprint), `a4c76186d17e3113c0a692a25bcec6fa0ee1a2ac` (dedup test), `5d067fc34afd3785379bb523c00a288846027505`, `84fdedb4430881a27f1691c768803cee89c86bf2`, `100e49d34206763e54a25b9be6c14b3d4cc24939` (dashboard metrics), `4cf4602b96ae16bc38ad1b742703bfa8d2e2fef4` (UI assertions), `f3265b5db85b0a22ee0ed10084585fcfc4945374` (documentation), `b349b72a0aab6e529c27e25e2c200cce1eb0325f` (README).


## 2026-12-17 — BTC pool price divergence added as a fail-closed consistency check

### Implementation
- Added `calculate_oracle_divergence()`: compares fresh Binance BTCUSDT reference price against the fresh THORChain Midgard `BTC.BTC` pool `assetPriceUSD`.
- Added a provisional 1.0% absolute divergence review threshold. Above it the input is `review_required`, which blocks the snapshot. The threshold is explicitly uncalibrated.
- The API now selects the BTC.BTC pool explicitly rather than relying on whichever pool happens to be the newest row.
- The check is forced to `unknown` when either price source is missing, and `stale` when a source exists but is not fresh. Missing/invalid oracle values remain in `missing_inputs`; review-required values remain unhealthy and block the snapshot.
- Portal panel now displays the divergence and marks a threshold breach for review.
- Added tests for normal deviation, threshold breach, missing reference, API input contract and BTC.BTC-specific storage lookup.
- Documentation explicitly states this is a Midgard-vs-Binance market consistency check, not direct access to every THORChain oracle/consensus feed.

### Commits
- `b23dc0ac905aee49d608d17df7bf87bfddc27f03` — divergence calculation.
- `551404acc9d3ad07adae6bb19e57034def1c0199` — API integration.
- `2a9f47ee19a342178a7a4207c5561c56182a1b5a` — pool-specific lookup.
- `955a298d6d4218333645116f2198dc848ed62f0e` — use BTC.BTC consistently.
- `a3429f0870b7a632a0a956d27c75ca22c02412ff` — freshness gate.
- `9df44a03367546cdf9102e3a4f3d905b09a94fd4` — metric tests.
- `d7d037546733a9b4d36e01a39cc0490c59bdfcd3` — portal display.
- `c6b3a3b33294be9505575790eacbe3d962ab2f27` — API/UI assertions.
- `d72c2a3846b904d80b11812c32eddcc3a126d9b4` — pool lookup test.
- `271d518794d9f91ce9a3825d0277a3eda8b7448d` — documentation.

### CI state
- Run `50081181186` (run 283) completed with 76 passed and 1 failed. The only failure was the expected classification of a missing price source: API returned `stale` rather than `unknown`.
- Corrected the API classification in commit `0199ec39d14d27a46570664d734d14aa7d256817`.
- Follow-up run `50081267466` (run 284) was in progress at the time of this entry. Its final result must be checked before declaring this oracle consistency slice green.


## 2026-12-17 — Oracle consistency CI passed; stablecoin monitor added

### Oracle consistency slice final verification
- GitHub Actions run `50081267466` (run 284) completed with `success`.
- **77 passed, 1 warning**.
- Passed SQLite/PostgreSQL tests, Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup and isolated restore, Docker Compose validation and full Compose startup smoke-test.
- This validates the Midgard BTC.BTC vs Binance BTCUSDT consistency check, missing/stale classification, and prior audit/metric work.

### New stablecoin price monitoring slice
- Added `DefiLlamaStablecoinClient` using the public stablecoins endpoint with current prices enabled.
- Default watchlist is configurable through `MONITORED_USD_STABLECOINS`; default symbols: `USDT,USDC,DAI,USDS,USDE`.
- Parser accepts only USD-pegged entries with numeric positive prices, omits null quotes, and fails closed on ambiguous duplicate symbols.
- Collector now polls and persists stablecoin prices alongside BTC and THORChain data. A stablecoin provider failure degrades the market collector heartbeat, which blocks dependent risk snapshots.
- Added SQLAlchemy `StablecoinPriceObservation`, storage methods and Alembic revision `0006_stablecoin_prices`.
- Protection snapshot evaluates latest quotes for every configured symbol, enforces 180-second freshness and reports worst absolute depeg. Provisional 0.5% deviation triggers `review_required`; threshold is explicitly uncalibrated.
- Missing price quotes and stale quotes block. Reserve sufficiency, issuer solvency and redemption liquidity are not inferred from price; `stablecoin_reserve_and_redemption_status` remains a separate missing input.
- Portal now displays stablecoin depeg status.
- Updated `.env.example`, Docker Compose environment, README, Capital Protection docs and backup CI expected Alembic head.

### Stablecoin commits
- `779f13c0645acd684f6393d28bec0060683f365a` — DeFiLlama client.
- `245f0b6f56a5068d572e72fa6b55376f45d021a8` — provider parser tests.
- `6aa28eb717462313125f46f0a800fd2b5156ed88` — storage model and methods.
- `42733fbaeef19e3df613c3ce22242b3593b56281` — Alembic revision 0006.
- `cad981c8f3ef7ec4c852e9cd927ab2b1006c98aa` — stablecoin depeg calculation.
- `3a602bc56b01c2e29a5280182036ea5f21a332b7` — depeg calculation tests.
- `4465e56c053356dbb86ca5d6931869a7f8032767` — collector integration.
- `a1f671646ee01fb3287c93374cf5ac489b9a0115` — collector tests.
- `39c4d300b8e59abe2b6c8ee55f542f67ff6c8524` and `9e39234716f83193c8c4531595c2573f07a25b73` — environment and Compose.
- `d5fc8003f3cf1a142803699e93dd1fc18b2e1d06` — API integration.
- `4bae89c93cf4e7b985d6eb96fb75b2566d48eb47` and `cfcb1ef181bc3abd54e838a68d11ed65a1c9f604` — storage/API tests.
- `abad3c124ecba658d587e0642acea8e1ef90f9c5` and `0498158baa167e98b476f223af36d43f9d9acded` — dashboard and UI assertion.
- `4fe99580125a28d1fde56ab938758202882721ea` and `0ed80cabb93d969550890f069134cffa0fb02e24` — product docs/README.
- `c9ca1e5cc13a9748d3decf90af1e1ed64797c167` and `9ccd1ed0e93ade9e334f531a4873702f8951df61` — CI restore revision and DR docs.

### CI state for stablecoin work
The stablecoin code, tests, migration and updated workflow have been committed. A fresh full CI result is still required; do not treat run 284 as covering the stablecoin changes because it predates them.


### Stablecoin migration failure analysis and correction
- Runs `50081667569`, `50081708172` and `50081740964` failed in PostgreSQL integration after the stablecoin migration was introduced. SQLite tests passed; the PostgreSQL error was `value too long for type character varying(32)` in Alembic's version table.
- Root cause: revision ID `0006_stablecoin_price_observations` exceeded Alembic's default 32-character version column.
- Corrected the revision ID to `0006_stablecoin_prices`; the migration filename remains descriptive. Updated the CI restore assertion and Capital Protection documentation.
- Fix commits: `6e678df86317c6531483b6bddf1d858f4429dfe2`, `0235102e43144fd821ee1a04d2e6b40d840cb672`, `4cd2aa807e54c31fb5ea07bd736e634c2fc41ee9`.
- Fresh full CI run `50082039512` (run 307) was in progress when this correction was archived. Stablecoin implementation is not marked fully green until that run succeeds.


### Stablecoin migration CI follow-up
- Run `50082039512` (run 307) successfully completed **83 tests**, Ruff, shell syntax and portal JavaScript syntax; encrypted backup/restore stage failed because that run was triggered by the migration-ID fix commit before the corresponding CI assertion update landed. Its restore check still expected the old long revision ID.
- The CI expected revision was then corrected to `0006_stablecoin_prices` in commit `0235102e43144fd821ee1a04d2e6b40d840cb672`.
- Stablecoin state was also added to `/v1/system/status`; the watchdog now treats unknown/stale/depegged quotes as operational alerts. Added API and watchdog tests.
- Follow-up commits: `12e906c657cbe4df9073b2976e997d34469acf71`, `77daab5ad8c27b90726acf3e17b7eb7ed5da08d7`, `109f32b4bceecab7dc1795f7e524eea05fdb1179`, `ddd64947f682986e30b44acae15dc1a1f1e9e1b3`, `3c097498e97839d0af3ff7775a6a9ad6d8756dff`, `45aca15a404bfee46e2777385d36083614932b97`.
- A fresh full CI run on the combined stablecoin implementation, corrected restore assertion and watchdog integration is still required.


## 2026-12-17 — Stablecoin monitor passed full CI; protocol incident gate implemented

### Stablecoin milestone final CI
- GitHub Actions run `50082298585` (run 318) completed successfully.
- **84 passed, 1 warning**.
- Passed SQLite/PostgreSQL tests, Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup and isolated restore, Docker Compose validation and full Compose build/start smoke-test.
- This run includes the DeFiLlama provider, stablecoin storage migration `0006_stablecoin_prices`, collector integration, API protection gate, system status and stablecoin watchdog alerting.
- The backup restore check confirmed the latest Alembic revision. This is a CI local-rclone restore test, not yet a real cloud/off-host restore.

### New protocol incident review gate
- Added `MarketStore.get_recent_high_priority_news()` for the latest 24-hour high/critical feed items.
- Added `calculate_protocol_incident_status()`: requires a fresh successful news-collector poll; any high/critical article becomes `review_required` and is included with title, source, trust tier, severity, tags and URL for human verification.
- Missing/stale/degraded news coverage blocks; no flagged article means only “none detected in monitored feeds,” never a guarantee of no incident.
- Integrated this state into `GET /v1/protection/inputs` and `GET /v1/system/status`.
- Watchdog alerts on `review_required` or unhealthy incident monitoring.
- Portal now displays incident-review count/status.
- Added tests for flagged reports, stale news heartbeat, API gate, watchdog alert and storage retrieval.
- README and Capital Protection documentation now describe the limitation: RSS keyword triage is not verified/exhaustive intelligence and cannot be cleared by an LLM.

### Incident gate commits
- `7924834ec4de5bded76c79819e43db78bc3fcd27` — recent high-priority news query.
- `2c5797834033cc15d4c978460d4b5e7e83d27e40` — incident status calculation.
- `e030fbdc037d8ed5f6a193441c6b311c07876744` — API/system status integration.
- `cb1ea0858cf89880848577db8be9ddbc73ebb401` — incident metric tests.
- `af07520743654f53d3ac79485ab88969924a7533` — API tests.
- `8b2bb911ecc09dab6a0410ac2d7822f1d3e8ebf0` — watchdog tests.
- `ad478781661000d6dbcc3c83acdeda156d070457` — watchdog incident alerts.
- `505124d8a4411eb0e9a66bb22b830085211af7c8` — dashboard incident display.
- `553313352c68fae5c0c4ec96c7e6f97f37f7ae71` — UI assertions.
- `e38f4d9bf149e679907ca277be41985350f7d610` — storage query test.
- `ca4f08b406491d843f1f14de2c76444ecde2b3ec` — incident gate documentation.
- `24fbf1501cf5f69c25e3df6ff5285dc1d072dfe9` — README.

### CI state
Run 318 validates stablecoin work but predates the new protocol incident gate. A fresh CI run on the combined incident-gate code and tests is still required.


## 2026-12-17 — Protocol incident gate passed CI; historical backfill added

### User
да,иди по плану

### Protocol incident gate CI result
- GitHub Actions run `50082633627` (run 328) completed successfully.
- **86 passed, 1 warning**.
- Passed SQLite/PostgreSQL tests, Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup and isolated restore, Docker Compose validation and full Compose build/start smoke-test.
- This run includes the protocol incident review gate, system status and watchdog integration, portal display, and tests for news triage/freshness.
- This remains keyword triage over configured RSS/Atom feeds, not verified or exhaustive incident intelligence.

### Historical backfill
- Added `src/bot/backfill.py` with `backfill_once()` and `python -m bot.backfill`.
- Fetches up to 365 daily BTCUSDT candles from Binance and daily BTC.BTC pool depth/price buckets from Midgard.
- Persists through existing idempotent storage methods; does not execute transactions.
- Added `HISTORY_BACKFILL_DAYS` (1–365) to `.env.example` and Docker Compose.
- Documented Compose command: `docker compose run --rm --entrypoint python collector -m bot.backfill`.
- Added tests for persisted counts and request bounds.
- Backfill commits: `4f2f6d69d3ceb64076364273d2e6a37ecee0c0ea` (module), `de265f59135bd7f1c5a56d813104b5b9006b2f27` (tests), `1d8e14674b8d206299dd5f94352730f8c0ccc6ea` (env), `74c8243369fa892190acc8642634a116bf179c74` (Compose), `38ba6cef5535434419ebb18f96d74fdac21b0dfb` (README), `dc717117d13c4e1956a3621457f156e1b442080d` (market data docs).

### Current CI boundary
Run 328 validates the incident-gate code but predates the new historical backfill module and Compose command. A new CI run on the backfill changes is required before that slice is marked green.


## 2026-12-17 — Read-only portfolio NAV adapter implemented

### Implemented
- Added `src/bot/portfolio.py` with strict YAML configuration parsing and Decimal-based NAV/concentration calculation.
- Allowed quote sources: Binance market candles, DeFiLlama stablecoin prices and THORChain Midgard pool USD prices.
- NAV is withheld unless every configured position has a fresh valid quote; no partial portfolio is presented as complete.
- Added `GET /v1/protection/portfolio` and integrated `portfolio_exposure_and_nav` into the protection snapshot.
- Added portfolio status to `/v1/system/status`; watchdog alerts when portfolio valuation is unknown, stale or invalid.
- Portal now displays NAV only when full quote coverage is available.
- Added `config/portfolio.example.yaml`; the real `config/portfolio.yaml` is git-ignored. Parser permits only asset, quantity, price source and quote reference; it rejects private keys, seed phrases and unknown fields.
- Collector can fetch additional Binance symbols via `PORTFOLIO_BINANCE_SYMBOLS` (default BTCUSDT). This allows RUNEUSDT or other supported symbols to be configured without hardcoding them into the app.
- API and collector receive `PORTFOLIO_CONFIG_PATH` from Compose.
- Explicit limitation: this is manual quantity configuration, not wallet balance discovery; LP positions, unclaimed fees, debt/liabilities, derivatives and off-chain assets are not included. No wallet key or signing permission is used.

### Portfolio commits
- `c16d0987f2a8ac342472cf801a547384f36610af` — portfolio parser and NAV calculator.
- `bd9bdb7621988ab0cfa1aac0ad48cc67193a768d` — portfolio calculation tests.
- `f72176138ddbfd3eba4a194d998d0b95194743af` — example config.
- `a24889289acba88583b767f75b7af094c1b2b893` — ignore private portfolio config.
- `7aba8b8b9d6dfc9c60f069bd8e8d5d727ac69b4c` — config path.
- `8f1a9e9b32201acdfefd8f80afd6a60bd16e340e` — portfolio API and protection integration.
- `66c5c55b48429664f01cdcb5c3a7b2b7ead9a683` — configurable Binance collector markets.
- `8052f091222007c8ed75b473d3ac908fa6c943b2` — collector market tests.
- `03dae69341d295e330578a73d4357f03171bc0c4` — portfolio market config.
- `12004245f5020e88883aee9da259bc73be007a5f` — Compose settings.
- `1651ba6b328ed8b7b30cf9955aa11e0547313e29` — system status.
- `2c997a7bd69c1dd3d218cbe76fc3a81589f34d41` — watchdog.
- `2bf63abf39205cbef02458f05cd65c54790f74ef` — API tests.
- `7c08a115edc6d2907654836a724c53a62b65456a` — watchdog tests.
- `03c341a0676e2ce6da5eddc25556564fc2031a34` — portal NAV display.
- `d1c4c3f8eadcd6a3c44e48fed973dd5ce48f9564` — strict config field allowlist.
- `d6da69c2901cd7b6b8e1fd43423f1ea38820b02b`, `a7917fda47adaeb0abe396dc93c8dde27e7a995f`, `a7f4784740cdeae0215c9c0b620ee2824b7915d9`, `484d27306432b401b3ac4867af73c975cb7b9f5c` — API tests, Compose env and documentation.
- `9b5dfa93e4d2993e7855db8edb0cadafa9df2494` — watchdog test-order correction.

### CI state
- Run `50083602844` (run 354) reached 94 passed, 1 failed. The sole failure was a test expectation ordering issue after adding the portfolio watchdog state; portfolio parsing, NAV, API, collector and Compose code tests passed in that run.
- Updated the expected issue ordering in commit `9b5dfa93e4d2993e7855db8edb0cadafa9df2494`.
- A fresh full CI run is required before marking portfolio integration green.


### Portfolio privacy hardening
- Public endpoints initially risked returning configured quantities and total NAV. This was corrected before any production deployment.
- `/v1/protection/portfolio`, `/v1/protection/inputs`, `/v1/protection/events` and `/v1/system/status` now redact position names, quantities and total NAV in public responses.
- Full internal portfolio snapshots remain in the database audit record for risk evaluation; the audit events API redacts the payload before returning it.
- Portal now shows only whether full portfolio coverage is available, not account values.
- Added tests for redaction helpers and public API responses.
- Security commits: `67942ca9758aecfb28c0e444fc0caf9addf18b2d` (API redaction), `f662fc07a48293c2f0d999449bcf660d748dbcda` (portal redaction), `3299232bce30cad4483fc79f3c9ff5b0264b4ff1` (redaction tests), `e166837766506f42e8debb9d8242f1a6f0aca8e0` (privacy documentation).
- This is not a substitute for production authentication/authorization, TLS or database access controls.

### Portfolio CI state
- Run `50083602844` (run 354) had 94 passed and one failed only due to expected watchdog issue ordering. Corrected in `9b5dfa93e4d2993e7855db8edb0cadafa9df2494`.
- Fresh full CI run `50084048005` (run 364) was queued at the time of this entry and includes the portfolio and privacy changes. Do not mark the portfolio slice green until it completes successfully.


## 2026-12-17 — Portfolio integration and privacy hardening passed full CI

### Final CI result
- GitHub Actions run `50084048005` (run 364) completed with conclusion `success`.
- **96 passed, 1 warning**.
- Passed SQLite/PostgreSQL test suites, Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup and isolated restore, Docker Compose configuration, full Docker Compose build/start smoke-test, API/collector/watchdog startup and heartbeat checks.
- This run validates the portfolio parser/NAV calculations, API protection integration, Binance market-symbol collection, privacy redaction, watchdog state and portal display.
- The backup test used CI's local rclone filesystem remote and an isolated PostgreSQL restore. This is not yet a real external cloud/off-host restore.

### Final README privacy clarification
- Commit `b547ecd165f20a5976635f48d374e927145bbb37` clarifies that public dashboard/API responses show portfolio coverage only; quantities and total NAV remain redacted until authenticated user-specific access exists.

### Next planned engineering stage
1. Add historical replay/calibration for BTC volatility, pool liquidity and review thresholds; do not treat provisional thresholds as production calibrated.
2. Expand portfolio support to RUNE and THORChain LP positions, fees, liabilities and public-wallet read-only balance discovery after user-specific public addresses are configured.
3. Add reserve/redemption and issuer-risk sources for stablecoins; a price near $1 is not reserve verification.
4. Add independent primary-source protocol/chain incident feeds and source coverage controls beyond RSS keyword triage.
5. Add authentication/authorization, private configuration deployment, database access controls and off-host immutable audit retention before any real portfolio data is deployed.
6. Continue Android/PWA packaging only after the backend security and operational gates are satisfied.

### Current boundary
The portfolio quantity file remains local and git-ignored; no holdings were supplied or configured. No wallet address, private key or seed phrase was requested or stored. The platform is still read-only/paper-only; no APK, production host, live trading or wallet signing has been delivered.


---

## 2026-12-17 — Историческая проверка риск-сигналов

### Пользователь
Да, продолжай.

### Ассистент
Продолжаю. Следующий этап — историческая проверка риск-сигналов: система должна не просто реагировать на заданные пороги, а уметь сравнивать текущие движения BTC и ликвидности THORChain с историческими данными, оценивать частоту аномалий и показывать, насколько надёжны выбранные пороги.

Важное ограничение сохраняю: историческая статистика не будет автоматически разрешать сделки или ослаблять защиту. Пока пороги не прошли проверку на независимом периоде, они останутся экспериментальными, а режим допуска нового риска — закрытым.

### Выполненная реализация
- Добавлен `src/bot/historical_research.py`: расчёт close-to-close доходностей для нескольких горизонтов, mean/median, RMS volatility, абсолютные p95/p99, хронологическое разделение train/holdout и частота превышения обучающего p99 на более позднем holdout.
- Включена проверка дубликатов временных меток и неположительных цен; при заданном интервале исключаются окна с пропущенными/нерегулярными свечами.
- Результаты явно помечаются `research_only`; код не меняет live thresholds, не подключён к risk gate и не разрешает исполнение.
- Добавлены unit-тесты в `tests/test_historical_research.py` и методические ограничения в `docs/HISTORICAL_RISK_RESEARCH.md`.
- Коммиты:
  - `2bf901e34a7486ac6a34483380c08338e763f352` — модуль исторического анализа.
  - `d8235187780b19b5e597f15e9338608f40487146` — тесты.
  - `c054a65519551486d68fd618e2bdc5bb53ad0e98` — документация.
- CI для последнего commit пока не подтверждён; проверка GitHub Actions ещё ожидается. Не считать тесты пройденными до фактического результата CI.
- Live risk gate остаётся fail-closed; `new_risk_allowed=false`, `execution_authorized=false`.

### Следующий шаг
Подключить read-only выборку исторических BTC candles из хранилища к исследовательскому отчёту и вывести endpoint/страницу с периодом, качеством данных, sample count и holdout-статистикой. Пороговые значения оставить только исследовательскими.


---

## 2026-12-17 — Подключение исторического анализа к порталу

### Пользователь
Да, давай.

### Ассистент
Продолжаю подключение исторической аналитики к порталу. Сделаю это отдельным исследовательским разделом: выбор периода, число фактических наблюдений, пропуски данных, волатильность, исторические экстремумы и проверка порогов на более позднем временном отрезке.

Принципиально важно: аналитика будет читать данные из базы, но не сможет менять действующие защитные ограничения или включать торговлю.

### Реализовано
- Добавлен read-only endpoint `GET /v1/research/btc/history?days=365&horizons=1,7,30`.
- Endpoint читает только локально сохранённые BTCUSDT дневные свечи и не инициирует сетевую загрузку.
- В расчёт попадают только закрытые свечи; горизонтальные доходности, пересекающие пропущенные дневные интервалы, исключаются.
- Ответ содержит число свечей, число пропусков, возраст последней свечи, stale-status, период, источник и статистику train/holdout.
- В веб-портале добавлена секция «Историческая проверка BTC», выбор периода 90/180/365 дней и таблица: sample count, RMS volatility, absolute p95/p99 и holdout exceedance.
- Добавлены тесты для пустого кеша, некорректных горизонтов, закрытых свечей и пропусков интервалов.
- На уровне API явно фиксируется `live_threshold_updated=false`; `execution_authorized=false`. Аналитика не меняет risk gate.
- Обновлена методика в `docs/HISTORICAL_RISK_RESEARCH.md`.

### Коммиты этапа
- `3fa2f1a6be4be8d76ca1873dd48c868c8193d72a` — API исторического анализа.
- `8bf797db75a6e72a865064133df7f921737fcff7` — HTML раздел портала.
- `0e4097db20b0c6887860717b25337d998f96366c` — frontend logic.
- `57a2166c29cae2dbf00080698bc7139f558c6119` — стили.
- `ed83e2fddd7cced5b5323587795abfb27bbcf51c` — изолированные API-тесты.
- `5d4829f23d7d338243f4b89c7ff2a63ac756608d` — качество данных и явная граница политики.
- `51e55bc60b82bb1a0fb692418f4e52b7c251e928` — тест запрета изменения порогов.
- `0d413c127347d878c4ac5873de739409ce948900` — документация endpoint.

### CI и проверка
- Предыдущий этап исторической статистики прошёл GitHub Actions run 372 успешно.
- Для нового endpoint/портала GitHub Actions запущены отдельные проверки на нескольких последовательных коммитах; на момент архивации последние запуски ещё выполняются/ожидают очереди. Успешный результат нового этапа пока не заявляется.
- Все шесть ключевых файлов API, frontend, CSS, тестов и документации прочитаны обратно из ветки и проверены на наличие внесённых изменений.

### Следующий шаг
Дождаться завершения CI и устранить найденные ошибки. После этого расширить исторический исследовательский контур на THORChain BTC.BTC pool depth/liquidity history и сравнить изменения глубины с движениями BTC, отдельно маркируя редкие/неполные исторические наблюдения.


---

## 2026-12-17 — Историческая аналитика BTC и THORChain

### Пользователь
Да, давай.

### Ассистент
Расширил исследовательский контур с BTC на историческую глубину пула THORChain BTC.BTC. В портале теперь предусмотрены отдельные аналитические таблицы для BTC и THORChain.

### Выполненная реализация
- Добавлен endpoint `GET /v1/research/thorchain/btc-pool?days=365&horizons=1,7,30`.
- Endpoint читает только локальный кеш исторических дневных бакетов Midgard с источником `thorchain_midgard_history`. Нерегулярные текущие снимки коллектора не смешиваются с историческими дневными точками.
- Добавлена фильтрация снимков по источнику в `MarketStore.get_pool_snapshots(..., source=...)`; существующие вызовы без фильтра сохраняют прежнее поведение.
- Asset depth (BTC) и RUNE depth (RUNE) анализируются раздельно. Их единицы не складываются; USD liquidity анализируется только если значение действительно пришло от источника.
- Нулевые/отрицательные значения исключаются из процентных расчётов и подсчитываются отдельно.
- Для рядов рассчитываются sample count, mean/median return, RMS volatility, absolute p95/p99 и holdout exceedance; пропуски дневных интервалов исключают пересекающие их окна.
- В API и интерфейсе добавлены freshness/gap индикаторы. Аналитика не инициирует сетевую загрузку и не изменяет risk gate.
- В портале добавлена секция «История глубины пула BTC.BTC» с таблицей для BTC depth, RUNE depth и USD liquidity (если доступно).
- Добавлены тесты для source-filtered storage, исторического API, пропусков, нулевых значений и наличия двух исследовательских секций в портале.

### Коммиты этапа
- `9f8592bf15543ba754389ea571863521e6a4217d` — фильтрация истории по источнику.
- `c3f7e52a7047bf7d45cf64938deb04c924ab2c26` — THORChain research API.
- `c24f8abc38e9ceb051d9535823e05b652325cb3a` — storage tests.
- `a38ec3d035e58f02303387ba162652fa0852060e` — API tests.
- `8819809cfcbde3c7b81a8c2939ec2459bb2daddb` — HTML panel.
- `b8a1550a71e05c7c1a2891ae2fb8f1ba9e931f27` — frontend logic.
- `e9b6240b18543ef7f5a1800849fa27792ff8d943` — CSS.
- `c5b3f80658942cad9a5c4c9a6bee025eb25b9e5c` — исключение неположительных значений.
- `3f3dc2a65ab03e137f0ef507403fb78090c82a2c` — тест нулевых значений.
- `9dd03679a8b281a88ab3986983d1a12cd1497206` — уточнение интерфейса.
- `eb67f9d809e12930fdca914aae0f01d70a3ce775` — отображение исключённых значений.
- `80ec3067b67cdf8f67f366f4726719668a427621` — документация.
- `f224ee293656e83661750d749e3aaed18e41160f` — тест наличия обеих панелей.

### CI / верификация
- Предыдущий BTC historical research этап прошёл GitHub Actions run 381 полностью успешно: тесты, Ruff, JavaScript syntax, encrypted backup/restore, Docker Compose config и Compose smoke test.
- THORChain research API commit прошёл GitHub Actions run 384 успешно.
- Для последующих коммитов с THORChain storage, UI и тестами запущены новые Actions runs; на момент архивации они ещё выполняются/ожидают очереди. Не считать весь новый этап проверенным до завершения последнего run.
- API, storage, frontend, CSS, тесты и документация прочитаны обратно из ветки и проверены.

### Следующий шаг
Дождаться CI последнего коммита, устранить возможные ошибки. Затем оценить полноту реальной исторической Midgard выгрузки и подключить сравнение BTC volatility с изменениями BTC.BTC pool depth; не подменять отсутствие USD liquidity расчётными догадками. Следом — резервные/issuer данные stablecoins и независимые протокольные инцидент-фиды.


---

## 2026-12-17 — Сопоставление BTC и исторической глубины THORChain

### Пользователь
Да, продолжай.

### Ассистент
Продолжил развитие исследовательской аналитики. Перед работой проверены GitHub Actions run 395 и архивный run 396: оба завершились успешно.

### Реализовано
- В `src/bot/historical_research.py` добавлен `correlate_daily_returns`: исследовательская Pearson-корреляция дневных процентных изменений BTCUSDT и BTC.BTC pool depth.
- Учитывается документированная семантика Midgard: depth values — состояние на конец интервала. Конец дневного UTC-бакета сопоставляется с завершившимся UTC-днём BTC candle.
- Используются только совпадающие UTC-дни и соседние наблюдения с точным интервалом 24 часа; пропущенные дни не интерполируются и не склеиваются.
- Отдельно рассчитываются BTC return ↔ BTC asset depth, BTC return ↔ RUNE depth и BTC return ↔ USD liquidity. USD-ряд остаётся пустым, если Midgard не предоставил USD liquidity.
- Для публикации коэффициента требуется минимум 30 совпавших дневных пар. При малой выборке или нулевой дисперсии коэффициент не показывается.
- В endpoint `GET /v1/research/thorchain/btc-pool` добавлены `btc_pool_correlation` и `btc_data_quality.daily_candle_count`.
- В портале добавлена таблица сопоставления: количество пар, Pearson r и статус для трёх рядов.
- В документации зафиксировано, что корреляция не доказывает причинность, не является прогнозом/сигналом и не влияет на live risk gate.
- `live_threshold_updated=false`, `live_risk_gate_changed=false`, `execution_authorized=false` сохранены.

### Изменённые файлы
- `src/bot/historical_research.py`
- `src/bot/api.py`
- `tests/test_api.py`
- `docs/HISTORICAL_RISK_RESEARCH.md`
- `src/bot/static/index.html`
- `src/bot/static/app.js`
- `docs/CHAT_TRANSCRIPT.md`

### Коммиты
- `86ca04d0e9a63c129d30e1d3fcef97764a677754` — корреляционная функция.
- `fc03eeae866713a5adfa51a4f3e4c413f8e8f167` — API.
- `bd752bc26bb193df40ba5acfe74d96caacde7287` — тесты.
- `11e4e9ae44f6ff39a50ce738805329fe4daceb0b` — методология.
- `2f63d4f7f1f668208f20ebc63ccab7445b5ad420` — BTC cache stub для API тестов.
- `05f83a4d75cef9aa3c61d0c6c6925ded847e148d` — таблица корреляции в HTML.
- `945862507ed2589236883a81e118feffb658a30a` — frontend rendering.
- `d8a35eb84e666b9e1f3a0d3927bf27894dc3d526` — проверка API response.
- `f5c5d3ed3abdfdfc9307ec9f43face11022d271f` — уточнение статистических тестов.
- `e996809fea1782a6615c60e0d209d0bc1e798aaf` — исправление синтетического тестового ряда для отрицательной корреляции.

### CI и верификация
- Первые тестовые запуски выявили несоответствие двух ожиданий в новых тестах; это были ошибки тестовых предположений о коэффициенте и размере выборки, исправленные последующими коммитами.
- Последний run на commit `e996809fea1782a6615c60e0d209d0bc1e798aaf` (run 406, ID `50094171666`) подтвердил успешное выполнение SQLite/PostgreSQL test suite, Ruff lint, shell syntax, JavaScript syntax, encrypted backup/isolated restore и Docker Compose config.
- На момент архивации полный Docker Compose build/smoke test ещё выполнялся. Полный CI пока не объявляется успешным до завершения этого шага.
- Источником методологии бакетов является официальная документация Midgard: https://midgard.thorchain.network/v2/doc.

### Ограничения и следующий шаг
- Реальная полнота истории в развёрнутой базе ещё не измерена: endpoint читает только локальный кеш и не инициирует backfill. Нельзя считать, что 365 дней уже доступны, пока система не развернута и не выполнен backfill.
- Корреляция является только описательной; короткая или неполная история приводит к withheld coefficient.
- После завершения CI следующий приоритет — расширить качество данных и coverage report для Midgard/BTC, затем построить отдельный stablecoin issuer/reserve/redemption risk monitor. Spot price deviation не будет выдаваться за доказательство резервного обеспечения.
- Режим остаётся read-only/paper; нет live execution, signing, production deployment, Telegram credentials или APK.


### Итоговая проверка CI (добавление)
- Run 406, ID `50094171666`, завершился `completed / success` для кода корреляции и тестового исправления.
- Подтверждено: `109 passed, 1 warning`; Ruff, shell syntax, JavaScript syntax, encrypted PostgreSQL backup/isolated restore, Docker Compose config и полный Docker Compose build/smoke test — успешно.
- Предыдущая запись о незавершённом smoke test относится к моменту архивации; теперь все шаги run 406 завершены успешно.


## 2026-12-17 — Обязательная аналитика биржевого стакана

### Пользователь
Учитывается ли в твоей аналитике наполненность стакана торгового?

### Пользователь
Добавь сейчас обязательно. Такие важные вещи надо учитывать. Что же ты так? Надо самому задумываться.

### Решение и реализованный первый слой
- Признано, что CEX order book depth — обязательная часть оценки рыночной ликвидности и риска выхода, а не опциональная функция.
- Добавлен `src/bot/providers/binance.py::get_order_book`: публичный Binance Spot REST depth snapshot, без API key и без торговых прав; ограниченный список depth limits и повторные попытки на временные ошибки.
- Добавлен `src/bot/market_liquidity.py`: расчёт best bid/ask, mid-price, spread bps, cumulative bid/ask notional depth в пределах 0.1%, 0.5%, 1%, imbalance, эвристическое выделение крупных видимых заявок и модельные buy/sell VWAP, fill ratio и slippage для $10k/$50k/$100k.
- Добавлен read-only API `GET /v1/market/orderbook/{symbol}?limit=1000`.
- В веб-портале создан раздел «Биржевой стакан и стоимость выхода» с переключением BTCUSDT/RUNEUSDT, таблицами глубины и оценкой моделируемого проскальзывания; добавлена навигационная ссылка.
- При недоступности или некорректности snapshot API возвращает unavailable, а интерфейс отображает ликвидность как неизвестную, не подставляя нулевой риск.
- В `protection_inputs` добавлен обязательный отсутствующий input `sequence_synchronised_centralized_order_book_depth_and_exit_cost`. Пока надёжный поток не реализован, система не объявляет этот аспект проверенным.
- THORChain CLP остаётся отдельной моделью непрерывной ликвидности и swap quote/slippage; он не подменяется CEX order book.
- Добавлен документ `docs/MARKET_LIQUIDITY_AND_ORDER_BOOK.md` с методикой, ограничениями и следующими инженерными воротами.

### Ограничения, которые нельзя скрывать
- Текущая реализация — point-in-time REST snapshot (`snapshot_only`), а не непрерывно синхронизированная книга. Она не видит надёжно время жизни заявок, скорость снятия/восстановления стенок и последовательность изменений.
- Крупные видимые заявки могут быть сняты или оказаться spoofing; видимая глубина не гарантирует исполнимую ликвидность.
- Расчёт проскальзывания — модель по публичным уровням, без комиссий, задержек, скрытой ликвидности и рыночного воздействия.
- Следующий обязательный этап: Binance diff-depth WebSocket, REST snapshot bridging, проверка update-ID continuity и автоматическая resync при любом sequence gap; затем сохранение исторических liquidity summaries для оценки устойчивости стенок, replenishment и depth collapse. Лишь после тестирования feed-health можно включать эти метрики в risk engine.
- Реальные сделки и подписание транзакций не добавлялись.

### Изменённые файлы и коммиты
- `src/bot/market_liquidity.py` — `74825f1d676d15f1ad1448358de5f337dfc9cc34`, исправление подписей диапазонов `e5d68e62de5a38b6b905bac190d832ee29d988c4`.
- `tests/test_market_liquidity.py` — `b7837322679170cd48b505c5f42073ecbb883967`, исправление тестовой границы диапазона `4a645fd077fab1b76f7d15801fc2a54d9a24e4ac`.
- `docs/MARKET_LIQUIDITY_AND_ORDER_BOOK.md` — `f3d9cdc08d47da2f645d5e93890881fd6748f2b6`.
- `src/bot/providers/binance.py` — `1a0cb9a036546146d098093b58ab1d03265f1130`.
- `src/bot/api.py` — `39e8c17a3ec0c29971521a67f65f4ae18fde359b`, fail-closed missing input and depth validation `550b3dd6e2ed06f7febe445072b2b9e2eb013812`.
- `src/bot/static/index.html` — `ba3b70ef454160e7b97974f786c75970e0e2f404`, nav `18a2c0ee502c9ff54af85757abf53847b548edb1`.
- `src/bot/static/app.js` — `cc9868868542674b6c0ffb43e7e7f179dc0c5ced`.
- `src/bot/static/styles.css` — `aa8bd15f47279af12db21406cb526049b68b33b9`.
- `tests/test_binance.py` — `944679d79f4dd9d1afe3c748d6fab0f556f3bc22`.
- `tests/test_api.py` — `a4bc651e24fc81a0cec28397509d8e9bc3e9bb71`, additional dashboard/limit checks `6294896ba6dcdb80281c76fac5e36c086b30c7a2`.

### CI и верификация
- Первые CI запуски нового этапа выявили неверное ожидание в тесте: тест ошибочно ожидал bid liquidity внутри диапазона 0.1%, хотя тестовая лучшая цена bid была на 1% ниже mid. Исправлено: диапазон 0.1% корректно ожидает нулевую глубину, а 1% — $9,900. Это ошибка тестового ожидания, не основание объявлять реализацию проверенной.
- На момент этой записи GitHub Actions run 424, ID `50097208855`, для исправленного commit `4a645fd077fab1b76f7d15801fc2a54d9a24e4ac` ещё выполняется. Полный CI результат не заявляется до завершения.


### CI addendum и уточнение расчёта выхода
- Run 424, ID `50097208855`, для исправленного тестового commit `4a645fd077fab1b76f7d15801fc2a54d9a24e4ac` завершился `completed / success`: 109+ suite (точное число в этом запуске не извлечено), tests, Ruff, shell/JS syntax, encrypted PostgreSQL backup/isolated restore, Compose config и полный Compose smoke — все шаги успешны.
- После проверки модели дополнительно уточнён sell-side simulation: для продажи задаётся целевое количество базового актива, эквивалентное выбранному USD notional по mid-price; расчёт проходит по bid уровням и показывает фактическую quote proceeds сумму и slippage. Это корректнее, чем ошибочно трактовать sell notional как целевую выручку в quote currency.
- Дополнительные коммиты: `47d776126cf706f711d1b08ae9dcc541aa21b733` — корректная модель sell-side размера; `ff601b81137d4cff7f639a1a88bb12e58fb9f673` — тест проскальзывания и quote proceeds.
- GitHub Actions для этих двух последних коммитов: runs 426 (`50097517763`) и 427 (`50097526331`) на момент этой записи прошли тесты, lint, syntax, backup/restore и Compose config; полный Docker Compose smoke ещё выполнялся. Не объявлять окончательный CI для последних sell-side изменений завершённым до получения итогового статуса.
- Последний fetch/read-back подтвердил файлы модуля, Binance provider, API, HTML/JS/CSS, тесты и документацию в ветке `foundation/modular-bot`. Полный transcript повторно проверяется после добавления этого addendum.


## 2026-12-17 — Непрерывный стакан, история ликвидности и защита от разрывов данных

### Пользователь
«Да уж постарайся, ты всё-таки эксперт, а не я. В твоём распоряжении весь интернет, все знания там. Работай дальше, приступай, давай, делай дальше.»

### Инженерное решение
Перевести order-book аналитику от единичного REST-снимка к поддерживаемой локальной книге заявок. Сверена с актуальной официальной документацией Binance Spot процедура snapshot bridging и проверки update-ID continuity. Источники:
- https://developers.binance.info/en/docs/catalog/core-trading-spot-trading/api/ws-streams/~
- https://github.com/binance/binance-spot-api-docs/blob/master/web-socket-streams.md

### Реализовано в ветке `foundation/modular-bot`
1. **Локальная книга Binance Spot** — новый `src/bot/orderbook_stream.py`:
   - открывает `<symbol>@depth@100ms` и буферизует события до REST-снимка;
   - строит книгу по `lastUpdateId`;
   - пропускает устаревшие события и требует, чтобы первое применяемое событие перекрывало `lastUpdateId + 1` в диапазоне `[U,u]`;
   - на последующих обновлениях проверяет отсутствие пропусков; количества трактуются как абсолютные, нулевой объём удаляет уровень;
   - при gap, disconnect или ошибке выбрасывает локальную книгу и пересобирает её от нового REST snapshot;
   - хранит до 5000 уровней на сторону, update ID сохраняется как 64-bit.
2. **Фоновый сборщик** — `src/bot/collector.py`:
   - отдельные непрерывные потоки BTCUSDT и RUNEUSDT по умолчанию;
   - reconnect с ограниченным backoff, раздельные статусы источников;
   - выборка каждые 15 секунд.
3. **Хранение и миграция**:
   - `OrderBookSample` и методы `MarketStore`;
   - Alembic migration `0007_orderbook_samples`;
   - 30-дневная retention, очистка старых выборок;
   - уникальный ключ symbol + observed_at.
4. **API**:
   - `GET /v1/market/orderbook/{symbol}` предпочитает свежую синхронизированную книгу; если она ещё не накоплена, REST snapshot остаётся явно помеченным `snapshot_only`;
   - `GET /v1/market/orderbook/{symbol}/history` отдаёт историю выборок;
   - `/v1/system/status` отображает здоровье BTCUSDT и RUNEUSDT.
5. **Аналитика устойчивости** — `analyze_order_book_history`:
   - сравнивает глубину bid/ask в диапазоне ±0,5% с предыдущей выборкой и медианой rolling window;
   - отслеживает исчезновение крупных видимых заявок между соседними выборками;
   - оценивает частоту сохранения текущих видимых стенок с допуском 5 bps;
   - provisional depth collapse: падение более чем на 50% относительно rolling median.
6. **Квалификация исторической базы**:
   - не объявляет часовой baseline готовым до минимум 200 выборок, окна не менее 45 минут, покрытия ожидаемых 15-секундных наблюдений не менее 75% и отсутствия разрывов более 45 секунд;
   - до квалификации статус `warming_up`, Capital Protection считает вход неполным;
   - будущие timestamps считаются stale.
7. **Защита капитала и уведомления**:
   - BTC order book включён в protection snapshot; при stale, warming_up, unsynchronised или depth-collapse состояние не считается healthy;
   - watchdog контролирует BTCUSDT и RUNEUSDT, отправляет системные предупреждения;
   - все пороги depth collapse и wall matching явно provisional/uncalibrated; не включают автоматические сделки.
8. **Портал**:
   - статус live book / warm-up / stale;
   - глубина, imbalance, spread, моделируемая стоимость выхода;
   - таблица истории за 24 часа;
   - видимое предупреждение о резком падении глубины и исчезнувших стенках.
9. **Тесты**:
   - локальная книга, duplicate updates, gap detection, удаление нулевых уровней;
   - интеграционный тест WebSocket fake stream + REST snapshot bridging + синхронизированная выборка;
   - storage round-trip/retention, API, watchdog, исторический warm-up и depth-collapse.
10. **Документация**:
   - `docs/SEQUENCE_SYNCHRONISED_ORDER_BOOK.md`;
   - обновлены README, `.env.example`, Compose и CI migration restore assertion;
   - добавлена зависимость `websockets`.

### Важные ограничения
- Проверено программно и CI, но это не означает, что производственный процесс уже запущен или что реальный поток Binance был проверен на постоянно работающем сервере.
- Сейчас только Binance Spot. Сравнение нескольких CEX (Bybit/OKX и др.), отдельный derivatives/funding/open-interest/liquidation feed и venue aggregation остаются следующими инженерными этапами.
- Публичные заявки могут быть отменены/переставлены; исчезновение заявки не доказывает spoofing. Видимая глубина не гарантирует исполнение.
- Расчёт VWAP/slippage не включает комиссии, задержку, скрытую ликвидность и рыночное воздействие.
- THORChain CLP по-прежнему отдельная модель, не CEX стакан.
- Live trading, transaction signing, APK и production deployment не добавлены.

### Основные коммиты
- `565bd81a8aaf089b1fe292b29dc0f002271e1805` — local order book stream.
- `86508e4005b431c34f7c892a94da21f506db717f` — migration 0007.
- `a3653995aa7fb06eb5411fb7dec4e3028f582254` — websockets dependency.
- `33da7962456681b2c55fa9e9aebbf5a733e6672d` — storage.
- `dfc1c9cf63209faa541de5d187af43082881fdc9`, `b0b964cf2016802de9233711a09a52ca343175e6` — collector and lifecycle.
- `34cb42c9d6b7bbe7167f3f89162876fbbe6228da`, `1d1e678a77b902c1cae2190a412a195e48949781` — Compose and env configuration.
- `3f96ca20debf6d08edb05115c23a4297abf19442` — API and capital protection input.
- `bc3355263db54f0b6411ce57c829a9aef2373d33` — depth collapse and wall persistence analysis.
- `370ac88d262fcb16abb96a4eb057e4942ed7cae1` — WebSocket bridging integration test.
- `de1fb287b8e9389f5b01aa3b67798264f744fd92`, `beacff4eb4f528d8b6e368a25b594fb50cd57efd`, `67e372140e557c3b09b8d9f22bda18b79790fe79`, `70d21f4de3e71b2961397fec46fd77f2fc3d8780`, `c35b24b915c14ba5501725257f699f574e18f1c1` — baseline warm-up, fail-closed and tests.
- `31501cbfa6a683f6f773fb64ea93f3ced502ee96` — methodology documentation.
- `b7cb7aebee7257d87712c7572e18cac0c6a6149e` — RUNE system health history integration.
- `8bec60f1818e45d67a5a87e9ed5e5175dded1a0c` — fix to load RUNE history before status analysis.

### CI evidence and correction log
- Runs `50100455583` and `50100501460` completed successfully: each reported 125 passed, 1 warning; lint, shell/JS syntax, encrypted PostgreSQL backup/isolated restore, Compose validation and full Compose smoke all succeeded.
- Run `50100799989` completed successfully after the fake WebSocket bridge integration test: 126 passed, 1 warning; full CI passed.
- Run `50101035127` completed successfully after wall-persistence tests: 127 passed, 1 warning; full CI passed.
- Run `50101352963` failed at `test_system_status_is_read_only_by_default` and `test_system_status_exposes_market_data_freshness` because the new RUNE health status referenced `orderbook_rune_analysis` before assigning it. The missing RUNE history query and analysis assignment were added in `8bec60f`. Do not hide this failed run; the corrected run `50101564030` is pending at the time of this archive update.
- All successful CI runs above include PostgreSQL integration, Ruff, portal JS syntax, encrypted backup + isolated restore and full Docker Compose smoke tests.


### Исправление RUNE health status и дополнительная защита от исчезновения стенок
- Исправлен NameError в `/v1/system/status`: для RUNEUSDT теперь действительно загружается часовая история перед анализом. Исправление commit `8bec60f1818e45d67a5a87e9ed5e5175dded1a0c`.
- Исправленный CI run `50101564030` завершился `success`: **129 passed, 1 warning**; PostgreSQL integration, Ruff, shell/JS syntax, encrypted PostgreSQL backup + isolated restore, Compose validation и полный Compose smoke — все прошли.
- Дополнительно добавлено: исчезновение видимой крупной заявки между двумя соседними выборками с прежним notional не менее $50,000 теперь выставляет `review_required`, даже если глубина пока не упала более чем на 50%. Это только сигнал на ручную проверку, не утверждение о spoofing.
- Коммиты wall-disappearance: `fac6e228eb430fa05262727bf74d16969256f4cf` — аналитика; `5a0ccc74b466d4809f54b648b37b8c336a718d22` — тест; `474e3852125831dbb71638f8a073cf757a5716ab` — портал; `d99e841f1daea54bdc75c8cca0ae0bb13f8725fa` — документация.
- CI runs `50101940392`, `50101978528`, `50102015243`, `50102039986` проверяют изменения wall-disappearance и transcript; на момент этой записи они выполняются/стоят в очереди. Не заявлять, что последние изменения уже прошли полный CI, пока эти запуски не завершены.


### Дополнение по тесту исчезнувшей стенки
- Run `50101940392` завершился fail на одном старом ожидании в `test_order_book_history_tracks_wall_persistence_and_disappearance`: после добавления $50,000 review threshold тест всё ещё ожидал `observed`, хотя новое ожидаемое поведение — `review_required`. Это тестовое ожидание, не сбой аналитического расчёта.
- Исправлено в `5a0ccc74b466d4809f54b648b37b8c336a718d22`: тест теперь проверяет review_required, исчезнувшую заявку и рассчитанный notional.
- Run `50101978528` после этого исправления уже прошёл test step; полный Compose smoke ещё выполнялся на момент записи.


### Итог CI после исправления теста wall-disappearance
- Run `50101978528` (commit `5a0ccc74`) завершился полностью успешно: **129 passed, 1 warning**; tests, Ruff, shell/JS syntax, encrypted backup + isolated restore, Compose validation и full Docker Compose smoke — success.
- Run `50102015243` (portal alert update), `50102039986` (documentation), и `50102109198` (transcript update) также завершились полностью успешно; все CI stages, включая Compose smoke и backup/restore, success.
- Изначальный тестовый отказ `50101940392` был исправлен и повторная проверка подтверждена.
- Следующая архивная запись об этих итогах — текущий commit transcript; после него также запущен CI.


## 17 декабря 2026 — обязательный модуль копи-трейдинга

Пользователь потребовал включить в портал отдельный раздел копи-трейдинга и обязательно реализовать его. Принято как обязательная часть продукта, а не просто заметка.

Создана спецификация `docs/COPY_TRADING_MODULE.md` (commit `7f5ce5ab7ab39a6b138ee8d1e4eee31596350d95`).

Ключевые требования:
- отдельный раздел портала: каталог стратегий/трейдеров, прозрачная статистика и качество данных, история сделок, риск-профили, активные копии и Telegram-уведомления;
- оценка не только ROI: net PnL после комиссий/funding/slippage, максимальная просадка, волатильность, экспозиция/плечо, tail losses, устойчивость по рыночным режимам и достаточность выборки;
- обязательный paper-copy этап с реалистичным моделированием latency, fees, funding, slippage, partial fills, precision и rejected orders;
- единый central protection gate: сигнал лидера не обходит защиту платформы; stale/unsynchronized/warming-up/degraded/review-required inputs блокируют открытие новой копируемой экспозиции;
- лимиты капитала, стратегии и совокупной экспозиции, плеча, дневного/недельного убытка, просадки, концентрации и ликвидности; pause/stop и global kill switch;
- строгая безопасность: отдельная авторизация, encrypted least-privilege API credentials, withdrawals disabled, никаких seed phrases/private keys, аудит и защита от duplicate/out-of-order/uncertain orders;
- live copy execution не включается этой спецификацией: текущий режим остаётся read-only/paper до отдельного согласия, security review и legal review;
- требования к выявлению survivorship bias, martingale/grid escalation, hidden leverage, style drift и сомнительной истории;
- юридическая проверка применимых требований ЕС/Нидерландов до запуска персонализированного копи-трейдинга; платное продвижение не влияет на риск-оценки и органический рейтинг.

На момент записи создана и сохранена спецификация; сам функциональный модуль ещё не реализован. Не заявлять, что копи-трейдинг уже доступен в работающем портале.


## 17 декабря 2026 — источники данных для копи-трейдинга и единый рейтинг

Пользователь спросил, откуда получать данные об успешных сделках, лучших трейдерах и рейтингах и как объединить их в портале.

Принята архитектура агрегатора из нескольких источников:
- биржевые рейтинги и публичные copy-trading feeds — OKX, Bybit, Bitget, Binance и другие после проверки фактической доступности, региональных ограничений, условий API и прав на использование/перераспространение;
- публичные on-chain данные — прежде всего Hyperliquid: адреса, fills, позиции и доступные PnL/equity observations; API имеет ограничения по глубине истории, а web leaderboard не следует автоматически считать документированным API;
- внешние агрегаторы вроде Kopyon можно оценить как ускоритель интеграции, но не как единственный источник истины. Проверить vendor, покрытие по каждому источнику, полноту/свежесть истории, rate limits, SLA, права на данные, экспорт, стоимость и возможность прямой сверки;
- пользовательские публичные wallet/account identifiers — только с маркировкой уровня проверки; никогда не запрашивать приватные ключи или секреты трейдеров.

В `docs/COPY_TRADING_MODULE.md` добавлен раздел Data acquisition and trader discovery strategy (commit `60adeea5a85e041d4f1286787376770198f2bb18`):
- единая canonical модель трейдера/сделки/позиции/перевода с provenance, timestamps, source tier, payload hash и completeness flags;
- trust tiers A (independently reconstructable), B (exchange-reported), C (vendor-normalized), D (self-reported/unverified); C/D не входят в verified ranking без независимой сверки;
- собственный рейтинг вместо копирования чужих leaderboard: net PnL после известных costs, max drawdown, tail/downside risk, leverage, exposure, consistency, capacity/liquidity, длительность истории и полнота данных;
- отдельные рейтинги по стилю и рынку; follower count, social popularity и headline ROI не являются доказательством мастерства;
- сохранять собственную историю с первого дня, не терять исключённых/неуспешных трейдеров (survivorship bias);
- direct adapters + replaceable vendor adapter; рекомендуемый пилот: один CEX copy-trading feed и Hyperliquid on-chain source, затем расширение;
- тесты полноты пагинации, дедупликации, transfers-adjusted PnL, fees/funding, partial fills, missing history и vendor/direct-source divergence.

Проверенные веб-источники в ходе исследования:
- OKX trader ranking methodology/help: https://www.okx.com/en-eu/help/copy-traders-how-to-choose-a-lead-trader
- Bybit copy trading API docs: https://bybit-exchange.github.io/docs/v5/copytrade
- Bitget API catalog: https://www.bitget.com/docs/catalog
- Hyperliquid info endpoint: https://hyperliquid.gitbook.io/Hyperliquid-docs/for-developers/api/info-endpoint
- Kopyon API and docs: https://kopyon.com/api/ and https://kopyon.com/docs/

Статус: multi-source strategy зафиксирована в документации. Реальные интеграционные адаптеры, рейтинговый pipeline и UI ещё не реализованы; не заявлять их как готовые.


## 17 декабря 2026 — пользователь поручил продолжать разработку по плану с учётом копи-трейдинга

Пользователь подтвердил, что источники данных и способ интеграции можно выбирать самостоятельно, и поручил продолжать работу по общему плану с учётом всех обсуждённых дополнений.

### Первый технический шаг по источникам копи-трейдинга
- Исследована актуальная официальная документация Hyperliquid Info API. Публичный `userFills` возвращает до 2,000 последних сделок; `userFillsByTime` ограничен 2,000 записей на ответ и доступной историей до 10,000 последних сделок. Портфельный endpoint `portfolio` даёт account-value/PnL history windows. Источник: https://hyperliquid.gitbook.io/Hyperliquid-docs/for-developers/api/info-endpoint
- Добавлен `src/bot/providers/hyperliquid.py`: read-only клиент публичного `POST /info`, строгая проверка публичного адреса, нормализация fill event, UTC timestamps, side, quantity, price, closed PnL и доступных fee полей, получение portfolio observations.
- Клиент не использует API secrets/private keys и не умеет подписывать, создавать или отменять ордера.
- Важное ограничение: fills и portfolio snapshots по отдельности не дают полного account PnL. Пока не сверены deposits/withdrawals/transfers, funding, open positions, fees и историческая полнота, данные помечены `ranking_eligible=false`. Никаких «проверенных лучших трейдеров» из неполной выборки не строим.
- Добавлены `tests/test_hyperliquid.py`: нормализация и сортировка fills, комиссии, частичный статус полноты, отказ на некорректный адрес и malformed payload.
- Обновлена `docs/COPY_TRADING_MODULE.md` с прогрессом и ограничениями.

Коммиты:
- `16330aa953ed108bf626ceb9690cf5926ca3ba7b` — Hyperliquid read-only adapter.
- `49f2c4b9cea551fef5fe20444b0c3fe57c1501ef` — initial tests.
- `9bc36b7b4effe7833f0d88eea613a7a3ad340186` — correction to test request assertions.
- `0255da52871e0d286ec322db010df8efa920a9c9` — copy-trading specification progress update.

На момент архивирования CI run `50106691901` для тестового коммита ещё выполнялся; успешный результат не подтверждён. Предыдущий run `50106685076` для добавления адаптера также выполнялся. Следующий шаг — дождаться/проверить CI, исправить возможные ошибки, затем построить canonical persistence и read-only discovery API, после чего подключить официальный биржевой leaderboard adapter и UI. Реальный copy execution остаётся отключённым.



### Второй источник discovery: публичный OKX leaderboard
- По официальной документации OKX подтверждён публичный endpoint `GET /api/v5/copytrading/public-lead-traders`: фильтры `sortType` (overview, pnl, aum, win_ratio, pnl_ratio, current_copy_trader_pnl), минимальный стаж, страницы до 20 строк, версии рейтинга и поля AUM, PnL/PnL ratio за последние 90 дней, win ratio, lead days, follower count и инструменты трейдера. Data version обновляется примерно каждые 10 минут, хранятся последние пять версий.
- OKX официальная документация указывает, что аккаунты, зарегистрированные в EU через my.okx.com, должны использовать API domain `eea.okx.com`; этот домен принят как default для адаптера, но он настраиваемый.
- Добавлен `src/bot/providers/okx_copytrading.py`: read-only клиент публичного leaderboard, Decimal-нормализация, строгие allow-list фильтров/пагинации, проверка ответа API и finite numeric values. Объявляет источник как trust tier B (exchange-reported), а `ranking_eligible=false`: чужой рейтинг не становится нашим verified ranking автоматически.
- Добавлен `tests/test_okx_copytrading.py`: endpoint, сортировка, EEA host, метрики, trust tier, ошибки API, NaN и параметры.
- Обновлена `docs/COPY_TRADING_MODULE.md`.

Коммиты OKX:
- `f6d307691b2a93a1f1e87853cc544863a2348d10` — OKX adapter.
- `7b2b040ef39d0b7b272669a25f8c7f0b82195294` — adapter tests.
- `35c2f554d0ac11c7dfee9adc97aff5802bcf3e74` — test cleanup.
- `647c8d455d2f11b02018ba29e1fe5acb8c4184f9` — source implementation progress documentation.

Официальные источники:
- Hyperliquid Info API: https://hyperliquid.gitbook.io/Hyperliquid-docs/for-developers/api/info-endpoint
- OKX API copy-trading endpoints: https://www.okx.com/docs-v5/en/
- OKX региональные API domains: https://www.okx.com/docs-v5/en/

На момент этой записи CI runs `50106718018`, `50106930342`, `50106944601` и другие проверки ещё выполнялись. Run `50106691901` (старый тестовый commit до исправления assertion) завершился fail: 132 passed, 1 failed из-за оставшегося `request.json()` в MockTransport test handler. Исправление внесено в `9bc36b7b4effe7833f0d88eea613a7a3ad340186`; окончательный статус последующих runs пока не подтверждён. Не скрывать этот отказ и не объявлять suite зелёным до полного успешного CI.



### Первый рабочий API/UI срез копи-трейдинга
- Добавлен `GET /v1/copy-trading/leaderboard`: read-only endpoint с allow-list фильтрами, нормализованными полями OKX, trust tier B и обязательным `ranking_eligible=false`.
- Добавлена отдельная навигация «Копи-трейдинг» и панель портала: Spot/Swap, сортировки биржи, PnL и PnL ratio за 90 дней, win ratio, AUM, стаж и количество копирующих. В UI явно написано, что это exchange-reported discovery, не независимая верификация и не гарантия результата копирования.
- Ошибки источника показываются пользователю. Ответы вставляются в DOM через textContent, а не HTML.
- Live-copy кнопок, API keys, торговых операций и исполнения пока нет. Все результаты остаются исследовательскими и не допускаются в verified ranking.

Коммиты API/UI:
- `c5bb5119b9bd8495aa133b812dd0bc8bc86b34f6` — API endpoint.
- `a3ded08752076a9b4fd8dc3c5cb43227ececbda8` — API tests.
- `ed82c83cbfac1150a12ebfdc9d01d90fd94b5dd3` — HTML navigation and panel.
- `fcef2246cf1d19f216cd4c636fd87e75c23d8cf4` — frontend API integration.
- `b01330d9275c3a7ef87863ca74b756a04b40888c` — responsive styling.
- `0ae6c8d1c1d1d8e3da9e845104cf5df2250f5502` — copy-trading specification update.

### CI correction log
- Run `50106930342` (commit `7b2b040`) прошёл тесты (**136 passed, 1 warning**), но упал на Ruff из-за одного неиспользуемого `json` import в новом OKX test.
- Import удалён в commit `35c2f554d0ac11c7dfee9adc97aff5802bcf3e74`.
- Run `50106944601` на исправленном commit завершился полностью успешно: **136 passed, 1 warning**; Ruff, shell/JS syntax, encrypted PostgreSQL backup + isolated restore, Compose validation и full Docker Compose smoke — success.
- API/UI commits `c5bb511`, `a3ded08`, `ed82c83`, `fcef224`, `b01330d` и текущие docs commits были в очереди/выполнении CI на момент записи. Их полный CI ещё не подтверждён.



## 17 декабря 2026 — продолжение разработки копи-трейдинга

Пользователь подтвердил продолжение работ по плану. Выполнено расширение публичного профиля OKX и интерфейса портала.

### OKX public trader profile
- Изучена официальная документация OKX Copy Trading API: https://www.okx.com/docs-v5/en/ (разделы Lead trader daily pnl, Lead trader stats, currency preferences, current lead positions, lead position history).
- В `src/bot/providers/okx_copytrading.py` добавлены методы для получения `public-stats`, `public-pnl`, `public-current-subpositions`, `public-subpositions-history`, `public-preference-currency`.
- Профиль возвращает win ratio, profit/loss days, copy trader PnL, average position notional, инвестиционный объём, cumulative PnL observations, открытые позиции, доступную историю закрытых позиций и предпочтения по активам.
- `public-pnl` документирован как накопительные наблюдения PnL/PnL ratio на даты, а не независимые ежедневные доходности. Сырые значения сохраняются как cumulative observations; drawdown/Sharpe не рассчитываются без корректной реконструкции equity curve.
- Закрытая история OKX ограничена последними тремя месяцами; выборка одного запроса максимум 100 позиций. Переводы и внешние cash flows не reconciled, полная lifetime equity curve не подтверждена. Все данные профиля остаются trust tier B и `ranking_eligible=false`.
- Добавлен API `GET /v1/copy-trading/traders/{unique_code}` с проверкой 16/18-character uniqueCode, market, period и limit.
- В интерфейсе добавлена кнопка «Подробнее» в строках рейтинга и панель профиля с открытыми позициями, доступными закрытыми позициями и явными ограничениями качества данных.
- OKX public API limiter: общий per-client async lock выдерживает минимум 400 ms между стартами запросов (не более 5 за 2 секунды). Для multi-process/multi-container production потребуется распределённый IP limiter.
- Реальные ордера, приватные API credentials, подпись, исполнение и копирование не добавлялись.

Новые commits:
- `07a42120148fd969162e238a87ac0d12d0b626e5` — OKX profile provider.
- `cbc04090cbc9965b1f7152c65484115dfd0c4e5b` — provider tests.
- `c5c7c7ffe0f2219426d3552864496cda7ba291f3` — profile API.
- `e0ce0b532ccbde90a685fe23903a517156bf7315` — API tests.
- `ee81e0e33bf8a4ea7cf3f29fab32188941368f9c` — profile UI container.
- `3ed827bc2bf2a010e7e0fa6bea1e7777b8569337` — profile interactions.
- `4a713e215b1c8f72b43cbacf1f61c60690cd074f` — profile CSS.
- `a706422c45b303cbd95ac0184e687ad82a228264` — test lint cleanup.
- `63fa6e8490778fbd03c1fb1a346d15616721ab24` — OKX per-client rate limiter and leaderboard unified through limiter.
- `2102a1c596679ba0f69c604fc50352dceb1c8bbe` — copy-trading specification update.
- `54403ccfcfaaf07211e5dd7c388ba360d2cc3152` — rate-limiter documentation.

### CI notes
- Runs `50108032345`, `50108009896`, `50107977519`, `50107956239` failed at Ruff, not at tests. The cause was one unused `Decimal` import in `tests/test_okx_copytrading_profile.py`; test stage itself showed **142 passed, 1 warning** on run `50108032345`.
- Removed the unused import in `a706422c45b303cbd95ac0184e687ad82a228264`.
- At the time of this transcript update, CI runs `50108104710` (cleanup commit), `50108153584` (profile docs), `50108193234` (rate limiter) and `50108224631` (limiter docs) were still in progress. Do not claim final green status until a complete full CI run on the latest source/docs commits finishes.



### Продолжение: собственная история наблюдений трейдеров
- Добавлена SQLAlchemy-модель `CopyTraderSnapshot` и Alembic migration `0008_copy_trader_snapshots`.
- Профиль OKX сохраняется в append-only JSON snapshots с ключом venue + unique_code + instrument_type + source + observed_at. Повтор той же временной записи идемпотентно пропускается.
- Storage принудительно выставляет `trust_tier=B` и `ranking_eligible=false`, независимо от входного payload. DB readiness теперь требует таблицу `copy_trader_snapshots`.
- Endpoint профиля сохраняет каждое успешно полученное наблюдение. Так постепенно формируется собственная временная история системы.
- Добавлен storage test на round-trip, idempotency, сохранение payload и запрет повышения trust/ranking flags. Обновлён API test fixture.
- Пока данные сохраняются при открытии профиля; автоматического discovery scheduler/periodic refresh ещё нет. Следующий шаг — ограниченный worker для выборочного обновления трейдеров с учётом OKX rate limit, retention и budget.

Коммиты persistence:
- `dd8eeb2617c90fdea9c7ca990a4a965c74cb189c` — storage model/methods.
- `ad18a356fe279c0e5bdd64f9e515878fdb20f563` — migration 0008.
- `ff29ba4cb4644d7bbbf7e5eabb92ddbc41c817f9` — profile endpoint persistence.
- `182ff9617514eb74f4e25bc131d43a771e56de04` — storage tests.
- `37e9c6124268c9520a2351934466b822653b4fd4` — API fixture correction.
- `7ff2f6a7d772c5012f96aa314df2d6f934fbe46e` — specification update.

### CI status during this stage
- Run `50108032345` (profile UI commit) completed tests with **142 passed, 1 warning**, but overall failed on Ruff due to an unused `Decimal` import in a newly added profile test. The import was removed in `a706422c45b303cbd95ac0184e687ad82a228264`.
- Run `50108153584` for the profile specification update completed successfully.
- Runs for the rate limiter, profile persistence, migration, API and storage test commits were still running when this note was prepared. Latest complete full CI for these changes is not yet confirmed.



### Продолжение: автоматизированный one-shot discovery
- Добавлен `src/bot/copy_trading_collector.py`: ограниченный read-only цикл получает до 20 лидеров на выбранный рынок из OKX leaderboard, затем собирает профиль каждого и сохраняет snapshots в БД.
- Поддерживает SWAP/SPOT, лимит лидеров, фильтр минимального стажа и период профиля. Ошибки отдельного рынка/профиля считаются и логируются, не маскируются как полный успех.
- CLI: `python -m bot.copy_trading_collector`.
- Настройки: `COPY_TRADING_MARKETS=SWAP,SPOT`, `COPY_TRADING_DISCOVERY_LIMIT=10`, `COPY_TRADING_MIN_LEAD_DAYS=3`, `COPY_TRADING_PROFILE_PERIOD=4`.
- Это one-shot job, не постоянно работающий daemon. Production schedule, distributed IP rate limiter, retention and monitoring ещё не настроены.
- Добавлены тесты bounded discovery, snapshot persistence, validation.
- CI workflow обновлён: restore test теперь ожидает Alembic head `0008_copy_trader_snapshots`, а не старую ревизию 0007.
- API source exceptions теперь отделены от storage exceptions, чтобы ошибки записи не выдавались как ошибки OKX.

Коммиты:
- `e1861ffabd9b8bcc8fad51ba71aef73a22d307a8` — discovery collector.
- `d11d84a2c68188d64929870e099433272fff46ce` — collector tests.
- `e2e133ee7cd51d66e6254c2cc02e4ac582176902` — CI migration head check.
- `e4971804524fa39540a0b6aceaf44540b93dab5a` — separate provider/storage failure handling.
- `7a6c689ba642f08876446d3f9eeb7e73d5750e84` — copy-trading spec update.

CI diagnostics:
- Earlier run `50108434420` failed PostgreSQL integration because model/readiness was committed before migration 0008 existed in that commit.
- Run `50108458759` / later backup restore runs failed because CI restore verification still hard-coded migration head 0007. Workflow now expects 0008.
- Run `50108473620` failed one API profile test because its fake profile lacked the new timestamp/identity fields. Fixture corrected in `37e9c6124268c9520a2351934466b822653b4fd4`.
- Run `50108032345` had 142 passed but Ruff failed due to unused Decimal import; corrected in `a706422c45b303cbd95ac0184e687ad82a228264`.
- Run `50108193234` (OKX rate limiter) passed, and run `50108153584` (profile spec docs) passed.
- At this transcript update, full CI for latest migration/collector/API/CI workflow commits still running; no green status claimed yet.


## 17 декабря 2026 — коммерческая модель доступа к копи-трейдингу

Пользователь подтвердил, что полноценное реальное использование раздела копи-трейдинга должно быть платным, а бесплатный доступ нужен только для ознакомления. Цель — не перегружать биржевые API, базу данных и инфраструктуру.

Зафиксировано в `docs/COPY_TRADING_MODULE.md`:
- Бесплатный ознакомительный режим: ограниченный общий кэшированный рейтинг, несколько ключевых показателей, выборочные фрагменты профилей, объяснение методики и обязательная маркировка источника/времени обновления.
- Платная подписка: полные доступные профили и история, расширенные фильтры/сравнения, графики рисков и результатов, watchlists, alerts и Paper Copy по мере реализации.
- Возможный VIP/Pro: углублённая оценка рисков, расширенные квоты мониторинга и портфельный Paper Copy. Цены и точные лимиты пока не определены.
- Ключевой принцип нагрузки: просмотр страниц читает общие данные из БД/кэша и не вызывает отдельные запросы к бирже на каждого посетителя. Сбор выполняется централизованно по расписанию с общими per-venue/IP бюджетами; премиальные запросы при необходимости дедуплицируются и ставятся в очередь.
- Лимиты и права доступа проверяются на сервере, а не только скрытием элементов UI. Платёжный статус не влияет на рейтинги и оценки риска.
- Не заявлять, что биллинг или paywall уже реализованы: предстоит выбрать провайдера и сделать auth, webhook-проверки, entitlement enforcement, отмены/возвраты, VAT и legal review для ЕС.
- Подписка не разрешает live trading. Раздел остаётся read-only до отдельно протестированного Paper Copy; реальное исполнение по-прежнему отключено.



## 17 декабря 2026 — консервативный периодический сбор данных копи-трейдинга

Пользователь поручил продолжать разработку самостоятельно и спрашивать только при реальной необходимости. Следующий небольшой эксплуатационный шаг — перевести уже существующий one-shot сборщик OKX в отдельный периодический сервис с низкой частотой.

Внесённые изменения:
- В `src/bot/copy_trading_collector.py` добавлен loop mode через `COPY_TRADING_LOOP=1`; без этой переменной CLI сохраняет прежнее one-shot поведение.
- По умолчанию период обновления 21 600 секунд (6 часов). Разрешённый диапазон — 900–86 400 секунд; агрессивный polling отклоняется.
- В `docker-compose.yml` добавлен отдельный сервис `copy-trading-collector`, запускающийся после миграций БД, с restart policy и консервативным лимитом 5 лидеров на рынок (SWAP/SPOT).
- Данные сохраняются в общей PostgreSQL; просмотры портала не создают отдельных запросов к бирже.
- Добавлены тесты допустимых и недопустимых интервалов.
- Это single-instance worker. Не масштабировать горизонтально без распределённой блокировки и общего per-IP rate limiter.
- Сервис и код остаются read-only: приватные ключи, API credentials и торговые операции не используются.

Важно: коммиты записаны в GitHub, но успешность полного CI для этих изменений должна быть подтверждена отдельным GitHub Actions run. Реальное production-развёртывание не заявляется.


## 17 декабря 2026 — кэширование публичных запросов копи-трейдинга

При проверке API обнаружено, что существующие endpoints рейтинга и профиля напрямую обращались к OKX при каждом запросе страницы. Это противоречило принятой модели бесплатного ознакомления через общий кэш.

Исправление:
- `GET /v1/copy-trading/leaderboard`: process-local TTL cache 10 минут, ключ включает рынок, сортировку, страницу, лимит и минимальный стаж.
- `GET /v1/copy-trading/traders/{unique_code}`: process-local TTL cache 30 минут, ключ включает трейдера, рынок, период и лимит истории.
- Внутри API используется lock на обновление каждого типа кэша, чтобы одновременные запросы не создавали лавину одинаковых запросов к бирже.
- Ошибки источника не кэшируются как успешные данные. Профильные snapshots продолжают идемпотентно сохраняться в PostgreSQL.
- Добавлены API tests, проверяющие, что два одинаковых запроса вызывают источник только один раз.
- Кэш пока локальный для одного процесса. Перед масштабированием API на несколько реплик потребуется Redis/DB shared cache и distributed limiter. Текущий Compose запускает одну API-службу.

## 17 декабря 2026 — явная свежесть кэша и stale-if-error для копи-трейдинга

При следующем инженерном проходе усилили устойчивость публичных OKX endpoints:
- Кэш рейтинга (TTL 10 минут) и профилей (TTL 30 минут) теперь возвращает состояние `fresh`, `cached` или `stale` и возраст данных в секундах.
- При истечении TTL и временной ошибке источника API отдаёт последнюю успешную запись с явной меткой `stale`, а не маскирует её под актуальную.
- Если успешной записи в кэше нет, API сохраняет поведение 503; ошибки не записываются как успешные данные.
- Добавлены тесты для stale-if-error отдельно для leaderboard и trader profile с проверкой возраста данных.
- Потребители портала обязаны визуально показывать stale/age; устаревшие сведения не могут служить основанием для новых торговых действий. Risk gate остаётся fail-closed.
- Изменения ожидают запуска CI; production deployment не выполнялся.

### Пользователь
тогда ты продолжай разработку,чтобы не тратить свое время,делай проект далее,а я займусь-заведу акки и потом сообщу,ок?

### Ассистент
Подтвердил, что разработка продолжается независимо от регистрации Railway и Spawndroid. До подключения сервисов работа ведётся через GitHub и CI: код, тесты, документация, сборка и подготовка автоматизации. Подключение внешней инфраструктуры будет выполнено после регистрации и явного предоставления доступа.

## 17 декабря 2026 — отображение устаревших данных в портале

- В таблице копи-трейдинга теперь показывается состояние кэша и возраст данных.
- Если OKX временно недоступен и API отдал последнюю успешную запись, интерфейс явно показывает «УСТАРЕВШИЕ ДАННЫЕ» и возраст в минутах.
- В карточке профиля также показываются состояние кэша и возраст; stale-профиль сопровождается предупреждением не использовать его для новых торговых решений.
- Добавлена проверка UI-контракта в API/portal test suite.


## 17 декабря 2026 — консервативная основа метрик копи-трейдеров

- Добавлен `src/bot/copy_trader_metrics.py`: расчёт доходности, максимальной просадки, годовой волатильности и Sharpe-style показателя только по положительным, timezone-aware наблюдениям equity.
- Введены строгие условия ranking-candidate: источник уровня A, не менее 180 календарных дней и 120 доходностей, разрыв между наблюдениями не более 36 часов, сверенные переводы, комиссии и funding.
- Биржевые показатели уровня B не допускаются в проверенный рейтинг. Неполные данные не превращаются в нули; некорректные наблюдения отклоняются.
- Добавлены unit tests на доходность/просадку, полные и неполные данные, гэпы, дубликаты и некорректные значения.
- Важно: модуль пока автономный, не подключён к ingestion и интерфейсу. Он не включает текущих OKX/Hyperliquid трейдеров в рейтинг автоматически. Это фундамент расчёта, а не готовый рейтинг и не рекомендация копировать сделки.
- Последний подтверждённый CI для предыдущего этапа stale-cache: run `50132289699`, job `test` завершён успешно. Новый CI для этих последних коммитов ещё должен быть проверен отдельно.


## 17 декабря 2026 — требование к качеству, надёжности и архиву диалога

### Пользователь
Попросил не торопиться: приоритет — качество и будущая надёжность системы; все изменения необходимо перепроверять. Также попросил продолжать сохранять чат с изменениями.

### Принятое рабочее правило
- Не ускорять разработку ценой сокращения проверок.
- Перед принятием изменений проверять корректность источников, граничные условия, ошибки и устаревшие данные.
- Не считать задачу завершённой только потому, что код записан в GitHub: отдельно подтверждать тесты, lint, сборку и соответствующий CI run.
- Разделять статусы: написано, закоммичено, локально/CI проверено, развёрнуто и реально проверено в окружении.
- Сохранять важные решения, изменения, известные ограничения и статусы проверок в этом transcript; после каждого обновления выполнять read-back из GitHub.
- Не включать реальные торговые операции, подписание транзакций или использование приватных ключей без отдельного явного согласования.

Последняя разработка: добавлен автономный модуль метрик equity-кривой трейдера и его unit tests. Модуль ещё не интегрирован в сбор данных или портал. CI run `50139257029` для этих изменений был запущен; на момент предыдущей проверки выполнялась инициализация контейнеров, итог не подтверждён.


### Разбор CI run 50139257029 и корректировка тестов

- Run завершился с failure на шаге тестов: 158 passed, 3 failed; lint и последующие проверки были пропущены из-за остановки job.
- Причины трёх падений: тест ожидал неверный приоритет статуса качества при несверенных переводах/издержках; тест разрыва истории искусственно создал дублирующий timestamp; тест передавал naive datetime, хотя контракт требует timezone-aware timestamp.
- Исправлены тестовые сценарии: статус теперь проверяется как `incomplete_reconciliation_or_gaps`; пропуск одной дневной записи создаёт реальный 48-часовой gap; отдельный тест проверяет одну валидную запись, а malformed timestamp/duplicate/zero equity ожидаются как ValueError.
- Изменение тестов записано отдельным коммитом `1d1c4d6422b78f8b03d40d87fb3c55dc8f274cc9`. Это пока не доказательство исправления до прохождения нового полного CI. Следующий run должен подтвердить все этапы.


### Дополнительная проверка статистической корректности метрик

При повторном просмотре обнаружено методологическое ограничение: умножение стандартного отклонения на sqrt(365) корректно только для примерно дневных наблюдений, а входной контракт ранее допускал произвольные интервалы. Исправлено fail-closed: annualized volatility и Sharpe-style показатель рассчитываются только при интервалах 20–28 часов; при нерегулярной/внутридневной/многодневной частоте они остаются null, а рейтинг блокируется. Добавлен отдельный тест на нерегулярную частоту. Документация дополнена. Изменения: коммиты `9719c8b` (код) и `3ea0897` (тест). Эти изменения ещё требуют отдельного полного CI; более ранний run `50139952026` проверяет предшествующий тестовый фикс, не этот новый код.


### Дополнительная защита входных данных equity-кривой

- При ревизии edge cases усилена проверка timestamp: naive, смешанные naive/aware и datetime с невалидной timezone-информацией отклоняются до сортировки, чтобы не получать неясный TypeError.
- Добавлена проверка, что рассчитанные доходности остаются конечными числами; крайние, хотя и конечные входные equity значения, которые дают переполнение при делении, отклоняются.
- Добавлены соответствующие тесты. Код: `cb4bd9b`; тесты: `160d887`. Ранее CI run `50139952026` завершился полностью успешно (все этапы, включая Docker build/smoke). Однако он проверял более ранний фикс тестов; текущие sampling и input-validation изменения проходят отдельные CI запуски, их результат ожидается.


### Надёжность сохранения снимков трейдеров

При ревизии параллельной работы API и планового collector обнаружен race condition: оба процесса могли проверить отсутствие одинакового snapshot, затем одновременно вставить строку и один из запросов получал IntegrityError. Исправлено: после IntegrityError выполняется точечное чтение по полному уникальному ключу; если запись уже существует, операция считается идемпотентным дублем, иначе ошибка повторно выбрасывается. Также добавлена строгая проверка timezone-aware ISO timestamp, нормализация venue/instrument/source/UTC и проверка длины полей до записи. Тесты добавлены в `tests/test_storage.py`. Кодовый коммит `2ffeebd`, тестовый коммит `5b5e46a`. CI run `50142609212` для кодового коммита был запущен; отдельный run для тестового коммита пока не обнаружен, поэтому этот этап ещё не объявляется проверенным. Архив и документация обновлены.


### Расширение Hyperliquid: funding и внешние денежные потоки

По официальной документации Hyperliquid Info API добавлены read-only методы `userFunding` и `userNonFundingLedgerUpdates` для заданного временного диапазона. Это важный пробел для equity reconstruction: funding влияет на чистый результат, а deposits/transfers/withdrawals должны быть отделены от торговой прибыли. События нормализуются по времени, сохраняют исходный delta payload, получают стабильный event ID (hash источника либо SHA-256 canonical payload), проверяются на соответствие диапазону. Страница ровно из 500 элементов помечается `possible_truncation=true` и не считается полной. Добавлены тесты на funding, deposit, сортировку, malformed amounts, временные границы и truncation. Код: `ddc3481`; тесты: `1f96824`. Эти примитивы пока не интегрированы в collector/storage и не дают права на verified ranking: ещё нужны pagination/reconciliation, dedupe на уровне БД, subaccount handling и сверка accountValue history. CI для самого свежего набора тестов ожидается.


### Подтверждение snapshot hardening и проверка Hyperliquid ledger

- Verification PR #1 для конкурентно-безопасной записи copy-trader snapshots и edge-case tests прошёл полный CI run `50142920216` (SQLite/PostgreSQL, lint, shell, frontend JS, encrypted backup/restore, Docker Compose config и build/smoke). PR #1 объединён в рабочую ветку squash commit `b799ac09316a0757801b8f5d75a1995e05c84ebe`.
- Для Hyperliquid funding/cash-flow ingestion открыт verification PR #2. CI run `50143268144` запущен, пока выполняется подготовка контейнеров; до полного успеха методы `userFunding` и `userNonFundingLedgerUpdates` не объявляются проверенными.
- PR #2 содержит текущую реализацию funding/ledger ingestion и дополнительные тесты на типы временных границ. Live execution не затрагивался.


## 17 декабря 2026 — Hyperliquid ledger ingestion: полный CI и merge PR #2

### Пользователь
Попросил продолжать разработку без остановок.

### Подтверждённый результат
- Последний commit PR #2: `e6519ec69e605ec0a366b61a4cf4a1b6165c7eb1`.
- GitHub Actions run `50143693381` завершился со статусом `success`. Проверены SQLite/PostgreSQL tests, lint, shell syntax, portal JavaScript syntax, encrypted backup/restore, Docker Compose configuration, Docker build и smoke test.
- Повторно проверены все шаги job: каждый завершился успешно.
- PR #2 “Verify Hyperliquid funding and cash-flow ingestion” успешно объединён squash в рабочую ветку. Merge commit: `25a487151230ce39a98297b5c8553b6a1c258336`.
- В PR вошли read-only методы funding и non-funding ledger updates, строгая валидация диапазонов/типов времени, проверка malformed amounts, сохранение исходных delta payload, маркировка потенциальной усечённости на лимите 500 и SHA-256 event ID от полного canonical payload. Разные события одной транзакции получают разные ID.

### Ограничения, которые остаются
- Hyperliquid ledger ingestion пока не подключён к постоянной таблице БД и циклу collector.
- Пагинация временных диапазонов, защита от отсутствия прогресса курсора, полнота fills и reconciliation с account value ещё не реализованы.
- Переводы между master/subaccounts и внешние cash flows нельзя автоматически трактовать как прибыль/убыток.
- Эти данные не дают текущим профилям право на verified ranking. Live trading и подписание транзакций не включались.

### Следующий инженерный этап
Спроектировать и добавить отдельное хранилище Hyperliquid ledger events с идемпотентной дедупликацией по venue/account/event_id, исходным payload, source transaction hash, event timestamp/type и метаданными полноты ingestion. Затем реализовать bounded pagination с защитой от повторяющихся timestamps и неполного диапазона, с тестами SQLite и PostgreSQL. После этого отдельно проектировать reconciliation с accountValue history, fills, fees, funding и cash flows.

Production deployment не выполнялся. Railway остаётся неподтверждённым к использованию trial credits; никаких платных ресурсов не запускать без отдельного согласования.


## 17 декабря 2026 — Hyperliquid ledger persistence, migration 0009 и полный CI

### Реализация
- Добавлена модель и таблица hyperliquid_ledger_events: уникальность по venue + account + event_id; сохраняются timestamp, event type, source transaction hash, trust tier, normalized delta и полный исходный raw payload.
- Добавлена таблица hyperliquid_ledger_ingestions: account, источник, исходный временной диапазон, время загрузки, количество событий, possible_truncation и complete.
- Реализован idempotent storage method save_hyperliquid_ledger_page; дубликаты не создают повторных строк. При конкурентной вставке выполняется один повтор после IntegrityError, чтобы подтвердить существующую запись.
- Валидация проверяет формат аккаунта, соответствие venue/account события, SHA-256 event ID, timezone-aware timestamp, временные границы страницы, длину source/type/transaction hash, словари delta/raw payload и boolean completeness flags.
- Сохранение принудительно устанавливает ranking_eligible=false. Страница по умолчанию incomplete; страницу с possible_truncation нельзя пометить complete.
- Добавлена Alembic migration 0009_hyperliquid_ledger_storage; readiness check требует обе новые таблицы. CI assertion для encrypted backup/restore обновлён на migration head 0009.
- Документ COPY_TRADING_MODULE.md дополнен описанием таблиц и ограничений.

### Проверка
- PR #3 успешно объединён squash в foundation/modular-bot.
- Последний CI run для точного head commit PR: 50145787099, conclusion success. Все этапы прошли: SQLite/PostgreSQL tests, lint, shell syntax, portal JS syntax, encrypted backup/isolated restore, Docker Compose config, Docker build и smoke test.
- Merge commit: 3a0f6a2e3a82d3550dcf5dcb7c48d9ab8ecda1e9.
- PR: https://github.com/russer111/test-connection/pull/3

### Ограничения
Пока нет автоматической bounded pagination, worker/collector для Hyperliquid ledger и сводного reconciliation с fills, funding и accountValue history. Таблицы готовы принимать сохранённые страницы, но сама история не загружается автоматически. Ни verified ranking, ни live trading не включены.

### Следующий этап
Реализовать пагинацию ledger endpoints с повторным использованием последнего timestamp как следующего startTime, overlap deduplication, строгой проверкой прогресса курсора и жёстким лимитом страниц. При отсутствии прогресса или достижении лимита помечать историю incomplete, не пропуская события и не заявляя полноту.


## 17 декабря 2026 — Hyperliquid ledger pagination с контролем полноты

### Реализация
- Добавлен HyperliquidLedgerHistory и paginated методы для userFunding и userNonFundingLedgerUpdates.
- Соблюдается документированная семантика Hyperliquid: следующая страница запрашивается с timestamp последней записи, startTime включительный.
- Пересекающиеся страницы дедуплицируются по SHA-256 event ID, вычисленному из полного canonical payload.
- Если в полном блоке есть несколько новых событий с одинаковым timestamp, тот же cursor может быть повторно запрошен в пределах жёсткого лимита.
- Повторная полная страница без новых event IDs завершает пагинацию с cursor_no_progress и complete=false.
- При временной HTTP-ошибке возвращаются уже собранные события с complete=false и stop_reason=upstream_error; некорректные данные по-прежнему вызывают ошибку.
- Один вызов ограничен максимум 20 страницами (до 10 000 ledger rows при 500 на страницу). Ограничение выбрано консервативно с учётом официального per-IP REST weight budget; оно не заменяет будущий общий распределённый limiter.
- Aggregate history совместим с save_hyperliquid_ledger_page: можно сохранять единое исходное окно и его итоговый complete/possible_truncation status.

### Тестирование
- Тесты покрывают inclusive cursor, overlap deduplication, повторные события с одинаковой временной отметкой, отсутствие прогресса, ограничение страниц, временный upstream error и сохранение полной истории в БД.
- PR #4 успешно объединён squash в рабочую ветку.
- Последний CI run для точного head commit PR: 50146735165, conclusion success. Полностью прошли SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation и Docker build/smoke test.
- Merge commit: 90baf622cc990263be33e1b047307f849f79ac95.
- PR: https://github.com/russer111/test-connection/pull/4

### Ограничения
Пагинация пока реализована на уровне provider methods и не подключена к постоянно работающему collector. User fills by time ещё требуют отдельной bounded pagination (API limit 2,000 per response and 10,000 most recent fills). Полная реконструкция equity и reconciliation с fills, funding, transfers и accountValue history ещё не выполнены. Verified ranking остаётся закрытым; live execution не включался.


## 17 декабря 2026 — Hyperliquid fills-by-time ingestion и pagination

### Реализация
- Добавлен parser Hyperliquid fills с сохранением полного raw payload, stable tid, canonical SHA-256 fallback ID, UTC timestamp, coin, side, direction, size, price, closedPnl, fee, feeToken и transaction hash.
- Numeric fields проверяются на конечность; size/price должны быть положительными; timestamp bool/non-integer/out-of-range отвергается; side/symbol/identifier валидируются.
- Добавлен read-only userFillsByTime endpoint adapter с aggregateByTime=false, inclusive startTime/endTime и pagination.
- Overlap страниц дедуплицируется по event ID. Учтены 2,000 fills/response, консервативная 500-row/distinct-block time-range boundary и 10,000 последних fills, доступных через API.
- Максимум 20 страниц на вызов; 10,000 уникальных fills приводят к history_cap_reached и incomplete result, без заявления lifetime completeness.
- Введён per-call estimated request-weight budget 1,000 с резервированием worst-case 120 перед каждым запросом. При превышении возвращается partial history со stop_reason=request_weight_budget. Учитывается базовый вес и неуспешного HTTP-запроса.
- Повторная страница без новых IDs прекращает пагинацию с cursor_no_progress; HTTP errors возвращают ранее полученные fills как incomplete; malformed payloads fail closed.
- Документ COPY_TRADING_MODULE.md обновлён по endpoint, limits, rate budget и ограничениям полноты.

### Проверка
- PR #5 успешно объединён squash в foundation/modular-bot.
- Последний CI run для точного head commit PR: 50148347276, conclusion success. Полностью прошли SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation и Docker build/smoke test.
- Merge commit: 47133b4317fa03eef5e0732c95e6a9a7e045568e.
- PR: https://github.com/russer111/test-connection/pull/5

### Ограничения
Fills пока не сохраняются в отдельную постоянную таблицу и не подключены к collector. История API ограничена последними 10,000 fills; данные не являются полной lifetime историей. Нет equity reconciliation, verified ranking или live execution.

### Следующий инженерный этап
Добавить отдельные append-only таблицы Hyperliquid fills и fill-ingestion metadata, идемпотентную запись и тесты SQLite/PostgreSQL. Затем связать ledger/fills/accountValue history и отдельно классифицировать внешние cash flows и внутренние переводы, не превращая переводы в прибыль или убыток.


## 17 декабря 2026 — Hyperliquid fills persistence, migration 0010

### Реализация
- Добавлены модели/tables hyperliquid_fill_events и hyperliquid_fill_ingestions.
- Fill events уникальны по venue + account + event_id; сохраняются UTC timestamp, symbol, side, direction, stable tid/fallback ID, source transaction hash, fee fields и полный raw payload.
- Quantity, price, closed PnL и fee хранятся строками Decimal, чтобы не терять высокую точность в SQLite и PostgreSQL.
- Ingestion metadata хранит исходный time window, pagination_complete, possible_truncation, history_cap_may_apply/reached, API history limit, estimated request weight, request budget и stop_reason.
- save_hyperliquid_fill_history идемпотентен; проверяет account/venue, event ID, timezone-aware timestamp/time bounds, finite positive size/price, finite PnL/fee, source, symbol/side, decimal storage length и consistency flags.
- ranking_eligible принудительно false. Incomplete/limited history не может стать complete при сохранении.
- Добавлена migration 0010_hyperliquid_fill_storage; readiness check требует новые таблицы; CI migration assertion обновлён на 0010.
- SQLite tests проверяют idempotency, exact Decimal text, raw payload, incomplete metadata и отказ при invalid data.
- PostgreSQL integration test выполняет alembic upgrade head, проверяет readiness, insert/read and idempotent duplicate.

### Проверка
- PR #6 успешно объединён squash в foundation/modular-bot.
- Последний CI run для точного head commit PR: 50149451686, conclusion success. Полностью прошли SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Docker Compose validation и Docker build/smoke test.
- Merge commit: e300fc26e8d3aa446150a1465d26d6fc5a0aa82c.
- PR: https://github.com/russer111/test-connection/pull/6

### Ограничения
Fills теперь можно сохранять в БД, но постоянный collector ещё не подключён. Нет автоматического discovery Hyperliquid lead traders, equity/cash-flow reconciliation, verified ranking, public deployment or live execution.

### Следующий этап
Получить и хранить accountValueHistory, затем построить reconciliation ledger + fills + funding + fees + account-value observations. External deposits/withdrawals должны быть отделены от internal transfers; неизвестные события исключать из verified return calculations. До завершения reconciliation ranking remains disabled.


## 17 декабря 2026 — Hyperliquid accountValueHistory / pnlHistory storage

### Реализация
- Добавлены parser/get_user_portfolio_history для публичного Hyperliquid portfolio endpoint.
- Раздельно сохраняются windows day/week/month/allTime и perp-specific variants; accountValueHistory и pnlHistory остаются отдельными метриками, окна не смешиваются.
- Timestamp проверяется на boolean/non-integer/duplicate/out-of-range; values and volume должны быть finite Decimal; отрицательный account value отвергается.
- Сохраняются raw payload каждого окна и raw point, а нормализованные значения записываются точными Decimal strings.
- Добавлены таблицы hyperliquid_portfolio_observations и hyperliquid_portfolio_ingestions.
- Наблюдения upsert по venue/account/window/metric/timestamp; каждый fetch сохраняется как ingestion snapshot с окнами, counts и completeness label.
- ranking_eligible всегда false; completeness = partial_until_transfers_funding_fills_and_equity_are_reconciled. Return/PnL не вычисляются.
- Migration file: 0011_hyperliquid_portfolio_history.py; Alembic revision id сокращён до 0011_hl_portfolio (лимит Alembic version_num — 32 символа).
- Readiness checks and CI migration-head assertion обновлены.

### Проверка
- PR #7 успешно объединён squash в foundation/modular-bot.
- Последний CI run для точного head commit PR: 50150869657, conclusion success. Полностью прошли SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Docker Compose validation и Docker build/smoke test.
- Merge commit: 47603516ecbcdad617627514159c81b5316eec1c.
- PR: https://github.com/russer111/test-connection/pull/7

### Ограничения
Portfolio windows сохраняются отдельно и являются исходными наблюдениями, а не проверенной доходностью. Не установлено, что history windows покрывают весь срок жизни аккаунта. Депозиты, выводы, internal transfers, funding, fees и fills ещё не сверены с изменением account value. Ranking remains disabled; collector and live trading are not enabled.

### Следующий этап
Сделать reconciliation layer, который классифицирует ledger events (external cashflow / internal transfer / trading income / unresolved), сопоставляет funding, fees, fills и accountValueHistory и формирует отчёт покрытия/остаточных расхождений. Не выдавать verified return или рейтинг, пока все источники и scope аккаунта не согласованы.


## 17 декабря 2026 — Hyperliquid ledger classification / reconciliation coverage

### Реализация
- Добавлен модуль src/bot/copy_trader_reconciliation.py.
- Классификация следует официальным Hyperliquid non-funding ledger event types:
  - deposit/withdraw — только external cash-flow candidates; withdraw fee остаётся отдельным полем.
  - internalTransfer/subAccountTransfer/spotTransfer/accountClassTransfer — internal-transfer candidates, не внешние потоки без подтверждённой account-family scope.
  - liquidation — liquidation event, не external cash flow.
  - vaultCreate/vaultDeposit/vaultDistribution/vaultWithdraw — unresolved vault flows.
  - vaultLeaderCommission/rewardsClaim — income candidates, не deposits.
  - spotGenesis — unresolved initial balance.
  - неизвестные, отсутствующие или противоречивые event types — unresolved.
- Все суммы разбираются как finite Decimal; bool/NaN/Infinity и отсутствующие обязательные поля отмечаются как invalid.
- Каждая классификация содержит raw delta, amount fields, related addresses, issues и verified_external_cashflow=false.
- History dataclasses теперь сохраняют account scope, чтобы reconciliation мог отклонять смешение разных аккаунтов; storage также проверяет account scope на write.
- Добавлен coverage report по allTime account value, кандидатам deposits/withdrawals, внутренним/vault/unresolved events, funding, fill closed PnL/fees и полноте источников.
- Неполные ledger/funding histories не дают net cashflow/funding total. При внутренних переводах, vault flows, unknown events или invalid amounts candidate net flow withheld.
- Report явно не вычисляет ROI/Sharpe/verified return; account value change не называется прибылью. verified_return_available=false, ranking_eligible=false всегда.

### Проверка
- PR #8 успешно объединён squash в foundation/modular-bot.
- Последний CI run для точного head commit PR: 50152362737, conclusion success. Полностью прошли SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Docker Compose validation и Docker build/smoke test.
- Merge commit: 87df151aea3ba6f6931738b9c9ca792d5f9cff0d.
- PR: https://github.com/russer111/test-connection/pull/8

### Ограничения
Классификация — это не доказательство того, что депозит/вывод является внешним по отношению к группе master/subaccounts. Internal transfers требуют account-family mapping; vault flows пока unresolved. Account value delta, funding, closed PnL и fees ещё не образуют проверенную доходность, поскольку не учтены все unrealized position mark changes, fees/flow semantics и полная lifetime coverage. Ranking disabled.

### Следующий этап
Сделать независимый account-family/scope model и сверить source payload semantics; затем построить reconciliation run с coverage, residuals и audit trail. До этого никакие candidate flows не повышаются до verified external cashflows и никакие trader rankings не активируются.


## 17 декабря 2026 — Hyperliquid master/subaccount family scope

### Реализация
- Добавлены публичные Info API методы userRole и subAccounts.
- role=user + корректный ответ subAccounts дают master + список subaccounts; каждый subAccountUser и master address валидируется, duplicate/mismatched rows rejected.
- role=subAccount/agent/vault/missing не даёт оснований угадывать master; scope_verified=false, members содержит только запрошенный адрес.
- Добавлен HyperliquidAccountFamily с source payloads, observed_at, role, master, members, completeness и scope_verified.
- Добавлена таблица hyperliquid_account_family_snapshots (migration file 0012_hyperliquid_account_family.py, Alembic revision 0012_hl_account_family). Снимки append-only; storage проверяет raw role, master/subaccount relationships, duplicate members and exact member-list agreement.
- Reconciliation classifier теперь признаёт internalTransfer/subAccountTransfer/spotTransfer внутренними только когда event account, user и destination находятся в проверенном master/subaccount family. Иначе перевод остаётся unresolved. accountClassTransfer внутренний для allTime view.
- Candidate net external flow withheld when transfer scope unresolved; verified return/ranking remain disabled.

### Проверка
- PR #9 успешно объединён squash в foundation/modular-bot.
- Последний CI run для точного head commit PR: 50154336590, conclusion success. SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Docker Compose validation and Docker build/smoke all passed.
- Merge commit: f5d998db2a276a9bdd67960f5a58ce7d712777d9.
- PR: https://github.com/russer111/test-connection/pull/9

### Ограничения
Family scope отражает список, возвращённый Hyperliquid на момент запроса; не доказывает vault ownership и не заменяет последующее обновление. Deposits/withdrawals остаются candidate external cashflows; vault flows remain unresolved. No ROI, verified return or trader ranking enabled.

### Следующий этап
Сохранить и использовать account-family snapshots при reconciliation runs; построить auditable report с source windows, account scope, event classifications, pagination/cap completeness and explicit unresolved items. Затем исследовать vault ownership and vault equity/history endpoints before attempting any vault reconciliation.


## 17 декабря 2026 — Hyperliquid vault exposure snapshots

### Реализация
- Добавлены публичные Info API методы userVaultEquities и vaultDetails.
- userVaultEquities парсится как point-in-time holdings конкретного пользователя по каждому vault; equity — finite non-negative Decimal, duplicate vault addresses rejected.
- vaultDetails сохраняет leader, metadata, APR/commission limits, followerState, follower rows, lockup timestamps и raw vault portfolio windows.
- follower equity/PnL parsed separately; non-finite or malformed data rejected.
- Discovery bounded: default 20 vault detail requests, hard maximum 50; если user has more vault positions, details_complete=false and stop_reason=max_vault_details.
- Migration file 0013_hyperliquid_vault_snapshots.py, Alembic revision 0013_hl_vault_snapshots.
- Added append-only tables: hyperliquid_user_vault_equity_snapshots, hyperliquid_vault_details_snapshots, hyperliquid_vault_discovery_ingestions.
- Storage validates account/vault linkage, raw vault identity, finite Decimal values, duplicate positions/details and completeness coverage; ingestion snapshot persists even when no vault positions exist.
- No vault trade/deposit/withdraw execution and no return/ranking activation.

### Проверка
- PR #10 успешно объединён squash в foundation/modular-bot.
- Последний CI run для точного head commit PR: 50155721732, conclusion success. SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Docker Compose validation and Docker build/smoke test all passed.
- Merge commit: 5d61e89c0f93c493583de237a758e93a67a2efc6.
- PR: https://github.com/russer111/test-connection/pull/10

### Ограничения
userVaultEquities is a point-in-time user holding snapshot, not a historical user-return curve. vaultDetails.portfolio is aggregate vault performance, not the follower's equity curve. These sources remain separate. Vault deposits/withdrawals/distributions are not yet reconciled to changes in the user's vault equity; no vault flows are treated as verified external cashflows or profit.

### Следующий этап
Сделать vault-aware reconciliation: сопоставить vaultDeposit/vaultWithdraw/vaultDistribution/vaultLeaderCommission с userVaultEquities snapshots and vaultDetails followerState; отдельно учитывать vault-level portfolio vs user-level equity, lockup and commissions. Keep any unmatched movement unresolved and ranking disabled.


## 17 декабря 2026 — Hyperliquid vault reconciliation coverage

### Реализация
- Добавлен build_hyperliquid_vault_reconciliation_coverage в src/bot/copy_trader_reconciliation.py.
- Отчёт показывает current user vault equity total/count, observed_at, число vaultDetails records с follower-state evidence, полноту ledger history и vault event counts по типам.
- События vaultCreate/vaultDeposit/vaultDistribution/vaultWithdraw/vaultLeaderCommission сопоставляются по vault address с текущим userVaultEquities snapshot только для coverage: match не доказывает владение на момент исторического события.
- Amounts не netted against current equity; vault events remain unreconciled. Vault aggregate portfolio windows не смешиваются с user/follower equity.
- vault_events_reconciled=false, verified_return_available=false, ranking_eligible=false всегда. Missing/incomplete sources surfaced as flags.

### Проверка
- PR #11 успешно объединён squash в foundation/modular-bot.
- Последний CI run для точного head commit PR: 50156577741, conclusion success. SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Docker Compose validation and Docker build/smoke test all passed.
- Merge commit: 96266df1ddf24d94a4e01a5fe58bcf7c4713b2f8.
- PR: https://github.com/russer111/test-connection/pull/11

### Ограничения
Coverage report is not a full accounting reconciliation. Current vault position is only point-in-time; a historical ledger event matching the current vault address is not proof of ownership at event time. No vault deposit/withdraw/distribution amounts are netted, no vault return is calculated and no trader ranking is enabled.

### Следующий этап
Перейти от разрозненных collectors к orchestration: регулярно обновлять master/subaccount family, userVaultEquities and vaultDetails snapshots, store per-source completeness/last-success, and persist auditable reconciliation runs that reference the exact source snapshots used. Keep all execution disabled.

## 18 декабря 2026 — Copy-trader metrics sampling hardening

### Реализация
- PR #12 объединён squash в foundation/modular-bot после проверки точного head SHA.
- Валидация source_tier, reconciliation flags, integer thresholds, timezone-aware timestamps и positive finite equity; boolean не принимается как число.
- Дубликаты одинакового момента времени отклоняются даже при разных UTC offsets; observations сортируются.
- Annualization factor рассчитывается из наблюдаемого среднего интервала между точками, а annualized volatility / Sharpe-style ratio публикуются только для регулярной приблизительно ежедневной выборки (mean gap 20–28h, отклонение каждого gap ограничено max(2h, 10% от среднего)).
- При нулевой дисперсии volatility=0 только для qualifying daily sampling; Sharpe остаётся null. Нерегулярная постоянная серия не annualized.
- Ranking eligibility остаётся закрытой без source tier A, 180d/120 observations, transfers и fees/funding reconciliation, и max gap <=36h.

### Проверка
- CI run 50173858007 завершился success на точном PR head f6291de58c388dc1b5ec6cec44a480a4cfeadcd6.
- Все шаги прошли: SQLite/PostgreSQL tests, lint, shell syntax, portal JS syntax, encrypted backup/isolated restore, Docker Compose validation, Docker build and smoke test.
- PR #12 успешно объединён squash; merge commit: a588aab276b27c31e731549bf45e6bda87028dde.
- PR: https://github.com/russer111/test-connection/pull/12

### Ограничения
Метрики остаются research-only. Это не включает проверенную доходность, рейтинг, copy execution, deployment или production live test. Рейтинг остаётся отключённым до полной сверки источников и денежных потоков.

### Следующий инженерный этап
Построить единый bounded Hyperliquid account-family collector: обновлять master/subaccount scope, fills, funding, non-funding ledger, portfolio history и vault snapshots с централизованным расписанием, лимитами запросов, idempotent persistence и отдельным completeness audit. Адреса аккаунтов должны быть явно заданы владельцем; никаких догадок о master address. Все операции остаются read-only.

## 18 декабря 2026 — Bounded Hyperliquid account-family collector

### Реализация
- PR #13 объединён squash в foundation/modular-bot: `8233c7dffa55aaa41ac3d5d38c34987379faa91a`.
- Добавлен optional scheduled service `bot.hyperliquid_collector`; пустой `HYPERLIQUID_ACCOUNTS` не выполняет upstream calls.
- Для каждого явно заданного root сначала сохраняется account-family scope; при ошибке discovery сборщик не расширяет scope и пропускает аккаунт.
- Последовательно собираются fills, funding, non-funding ledger, portfolio history и vault discovery.
- Ограничены root/member/page/lookback/vault budgets; Info calls сериализованы с inter-request delay; ошибки изолируются на уровне source/account.
- Повторяющиеся family members across roots deduplicated; funding and non-funding counters separated; source completeness passed through without coercion.
- Никаких private keys, signatures, orders, capital movement, verified returns or ranking.
### Проверка
- CI run 50176533558 для точного head `5715adf6c11fa4864f1f5fdd85d2d4fd58073fa8` завершился success; SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation/build/smoke все passed.
- PR: https://github.com/russer111/test-connection/pull/13

### Ограничения
Collector пока не включён в Railway и не получает реальные account addresses: `HYPERLIQUID_ACCOUNTS` пуст. Сборщик сохраняет source data, но не делает reconciliation, verified PnL или ranking. Production deployment/live test отсутствует.

### Следующий этап
Сохранять immutable reconciliation coverage runs с exact source ingestion IDs, report hash and unresolved flags; no verified return/ranking activation.


## 2026-12-18 — Hyperliquid immutable source snapshot linkage (initial pending note; superseded by merged PR #15 below)

- PR: https://github.com/russer111/test-connection/pull/15
- Branch: `feature/hyperliquid-collection-audit-linkage`.
- Adds migration `0015_hl_collection_sources` and append-only `hyperliquid_collection_source_snapshots`.
- Each provider result is serialized into strict JSON with decimals preserved as strings, UTC-normalized aware timestamps, non-finite numeric rejection, and a 10 MB per-snapshot limit.
- Content-addressed snapshots are deduplicated by venue/account/source/hash. Concurrent duplicate insertions re-read the winning row.
- Collector now saves operational source data, then freezes the exact provider result into the immutable snapshot table. Audit refs use these snapshot IDs, not operational ingestion IDs that can be upserted.
- Audit persistence validates that every non-null source ref resolves to the same venue, account and source key. Failed/missing sources remain null.
- Collector creates a coverage audit for each account with at least one report input. If all portfolio/fill/funding/non-funding report inputs fail, it records an audit failure instead of manufacturing an empty report.
- Tests added for immutable content-addressed snapshots, account/source binding, collector source capture and exact per-account audit refs.
- This was the initial progress note before the final CI run. PR #15 was subsequently merged after the complete CI suite passed on its exact final head; see the verified merge record below.
- Safety remains unchanged: coverage-only; verified returns, ranking, trade execution and capital movement remain disabled. No Railway deployment or paid services used.


## 2026-12-18 — Hyperliquid reconciliation audit persistence (PR #14 merged)

- PR: https://github.com/russer111/test-connection/pull/14
- Merge commit: `ddf1fdbc3727ad567a4466bb5ccd2af6545f1dd4`.
- Adds immutable reconciliation audit envelopes with exact six-source reference map, schema validation, canonical SHA-256 report hash and idempotent persistence.
- Keeps audit classification `coverage_only_unverified`; verified return and ranking flags remain false.
- Migration `0014_hl_recon_audit`.

## 2026-12-18 — Hyperliquid immutable source snapshot linkage (PR #15 merged)

- PR: https://github.com/russer111/test-connection/pull/15
- CI run `50179027792` passed on exact head `a616755df0a5ddca99b3a11b0d57de28b9c8bd73`: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation, Docker build and smoke test.
- Squash merge commit: `d4e5abefa2b0e4f027545a3c936ca02f919212eb`.
- Migration `0015_hl_collection_sources` creates append-only, content-addressed `hyperliquid_collection_source_snapshots`.
- Collector freezes the exact provider payload for account family, fills, funding, non-funding ledger, portfolio and vault discovery after operational persistence. Audit refs use immutable snapshot IDs, never mutable operational ingestion IDs.
- Every non-null audit ref is checked against venue, account and source key. Account-family evidence is scoped to each included account. Missing/failed sources remain null; no latest-row substitution.
- Payload serialization preserves decimal precision as strings, timezone-aware timestamps, rejects non-finite numbers and enforces a 10 MB limit. Concurrent duplicate insertions re-read the winning content-addressed row.
- Collector creates coverage audits when usable report inputs exist; no fabricated empty report when all portfolio/fill/funding/non-funding inputs fail.
- Safety remains unchanged: coverage-only, verified returns/ranking disabled; no signing, trade execution, capital movement, Railway deployment or paid services.


## 2026-12-18 — Hyperliquid collection-cycle manifests (PR #16 merged)

- PR: https://github.com/russer111/test-connection/pull/16
- CI run `50180369356` passed on exact head `2eb2eff2413795e03fee068c4e015c3b867bd1bf`: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation, Docker build and smoke test.
- Squash merge commit: `3384a8836a2b4c4e6efb2551d72c883c63ec2abe`.
- Migration `0016_hl_collection_cycles` adds durable per-root `hyperliquid_collection_cycles` records. A row is created before upstream family discovery and finalized as `completed`, `partial` or `failed`; an interrupted process leaves a visible `running` record.
- Each cycle manifest stores per-account exact six-source immutable snapshot IDs, source persistence states, matching reconciliation audit ID, coverage flags, scoped error codes and bounded counters.
- Finalization validates root membership, account/source ownership, exact equality between cycle and audit source maps, audit/account ownership, all-six-source requirement for completed accounts, strict JSON and 1 MB payload cap. Finalization is idempotent for identical payloads and serialized with a database row lock.
- The configured root is retained under family caps regardless of provider member order. Already-collected overlapping members are recorded as `skipped_duplicate` without creating orphan family snapshots.
- Cycle `completed` means all bounded acquisition/persistence steps and audit storage succeeded; it does not mean complete historical coverage, verified returns or ranking eligibility.
- Verified returns/ranking remain disabled. No signing, trading, capital movement, Railway deployment or paid services.


## 2026-12-18 — Protected Hyperliquid collection-cycle observability API (PR #17 merged)

- PR: https://github.com/russer111/test-connection/pull/17
- CI run `50181307565` passed on exact head `6f384e2149f509552afd8fa76b328146432bd044`: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation, Docker build and smoke test.
- Squash merge commit: `171941bc1a16f26f562188913be9ae9b24759901`.
- Adds `GET /v1/admin/hyperliquid/collection-cycles`, protected by `Authorization: Bearer` using `ADMIN_API_TOKEN`.
- Endpoint remains disabled with HTTP 503 unless a secret of at least 32 characters is configured. Invalid/missing credentials receive HTTP 401. Comparison uses constant-time comparison of fixed-length SHA-256 digests.
- Response is marked `Cache-Control: no-store, private` and `Pragma: no-cache`; it returns only cycle/account provenance metadata, source IDs/statuses, audit IDs, bounded counters, scoped error codes and coverage flags. Raw provider payloads are not exposed.
- Optional root-account filter and bounded result limit are validated.
- Docker Compose passes the optional secret only to the API service. `.env.example` keeps it empty; no actual secret is created, committed or deployed. The endpoint is an admin diagnostics interface, not a public customer API.
- No Railway deployment, paid services, signing, trading or capital movement.


## 2026-12-18 — Protected Hyperliquid reconciliation report API (PR #18 merged)

- PR: https://github.com/russer111/test-connection/pull/18
- CI run `50181951238` passed on exact head `51aff78a885e7e20949d2f3f108bdbed261f6d89`: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation, Docker build and smoke test.
- Squash merge commit: `b7c70980a4555899b99204b942cb1b5e6ab7dd14`.
- Adds `GET /v1/admin/hyperliquid/accounts/{account}/reconciliation-runs`, protected by the same `ADMIN_API_TOKEN` bearer guard (minimum 32 characters).
- Returns persisted coverage reports, content hashes and exact six-source references for the validated account. Does not expose raw provider payloads. Response is private/no-store.
- Verified-return and ranking flags are forced false at both envelope and nested report level.
- This remains an operator diagnostics interface. Candidate flows and observed PnL components are not verified returns and cannot be used for rankings.
- No token was created or provisioned. No deployment, signing, trading, capital movement or paid services.


## 2026-12-18 — Hyperliquid accounting semantics and double-counting safeguards (PR #19 merged)

- PR: https://github.com/russer111/test-connection/pull/19
- CI run `50182938486` passed on exact head `c458c7ed89bce4c4b4c4badf970e396a388647a8`: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation, Docker build and smoke test.
- Squash merge commit: `13a1c35d4c5b7992bf656c58371f131be83472de`.
- Every Hyperliquid reconciliation audit now carries structured `accounting_semantics` plus four official documentation URLs.
- The report records that portfolio PnL is account value plus deposits minus withdrawals; account value includes unrealized PnL and vault balances; portfolio graphs are sampled on deposits/withdrawals and every 15 minutes and are not recommended for precise accounting.
- It records that funding posts to account balance and Hyperliquid's `closedPnl` includes fees on closing fills (opening fills are fee-only). Explicit safeguards prohibit adding funding or fill fees again to account-value change/closed PnL.
- Additional report flags expose these precision and double-counting hazards. No return calculation was introduced.
- Verified returns and ranking remain hard-disabled.
- Official sources are listed in `docs/COPY_TRADING_MODULE.md` and embedded as provenance in the audit payload.


## 2026-12-18 — Watchdog deferred Telegram alert delivery (PR #20 merged)

- PR: https://github.com/russer111/test-connection/pull/20
- CI run `50183589701` passed on exact head `819e86589195df6f18734a6ba850b2724210a873`: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation, Docker build and smoke test.
- Squash merge commit: `0373abd85c28e757aebdb63939cc4ef412f3c186`.
- AlertManager no longer records a fault signature as active when Telegram credentials are absent. If the same fault remains when credentials later become available, the next watchdog cycle delivers it.
- Successful delivery deduplication and retry after transient Telegram failures remain intact. Recovery is cleared only after a confirmed recovery message.
- Documentation now explicitly states deduplication state is process-local and resets on watchdog restart; this is not yet a durable notification outbox.
- No Telegram credentials configured, no message sent, no deployment and no trade execution.


## 2026-12-18 — Durable watchdog Telegram notification outbox (PR #21 merged)

- PR: https://github.com/russer111/test-connection/pull/21
- CI run `50185010739` passed on exact head `80982125f8407d0653d5961b0dbe39a3d1f65280`: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation, Docker build and smoke test.
- Squash merge commit: `1f978f97c0326c793b5bae45875dc207d9c35d6a`.
- Migration `0017_notification_outbox` adds singleton persistent watchdog state and append-only Telegram notification outbox.
- Fault/recovery transitions are persisted before sending. Unchanged signatures are deduplicated across watchdog restarts. Events remain pending without Telegram credentials and deliver in order once configured.
- Delivery uses row-locked leases, expired-lease recovery, bounded exponential retry backoff (30 seconds to 15 minutes) and FIFO ordering so recovery cannot overtake an earlier failed fault.
- Delivery is at-least-once, not exactly-once: a process crash after Telegram accepts a message but before DB acknowledgement can cause a duplicate.
- Watchdog connects to shared Postgres in Compose but starts independently of API/database startup. If storage is unavailable it falls back to best-effort process-local delivery so infrastructure faults can still be alerted; that fallback may duplicate after DB recovery.
- Outbox stores operational message text only; no Telegram token/chat ID. No Telegram credentials configured, no messages sent, no deployment.


## 2026-12-18 — Продолжение разработки

### Пользователь
далее иди

### Ассистент
Продолжена разработка без запроса дополнительных действий от пользователя. После PR #16–#21 выполнены:
- immutable Hyperliquid source snapshots и collection-cycle manifests;
- защищённые административные API для просмотра циклов и reconciliation reports;
- официальные Hyperliquid accounting semantics и запреты на двойной учёт;
- исправление отложенной отправки Telegram-alerts при поздней настройке credentials;
- durable PostgreSQL notification outbox с leases, retry backoff и FIFO delivery.
Все перечисленные PR прошли полный CI на точных head SHA и были влиты в `foundation/modular-bot`. Текущие ограничения: Telegram credentials не настроены, Railway deployment не выполнялся, APK не собран, verified returns/ranking и live trading выключены.


## 2026-12-18 — Copy-trading source matrix (PR #22 merged)

- PR: https://github.com/russer111/test-connection/pull/22
- CI run `50185667894` passed on exact head `906723f87ab073ec443e15749b5a260749a42342`: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation, Docker build and smoke test.
- Squash merge commit: `6566455a77d4ed6e6c21bde71973e12db50bcab1`.
- Added `docs/COPY_TRADING_DATA_SOURCES.md` and updated the product master plan with a venue/source matrix.
- OKX remains the integrated exchange-reported public discovery feed (trust tier B, EEA API host). Hyperliquid remains address-scoped public data and coverage-only.
- Binance Futures Smart Money and Copy Trading Leaderboard are documented as official UI products, but not integrated because no supported public API contract was identified in reviewed developer documentation. No scraping or private endpoint reverse-engineering.
- Bybit's reviewed copy-trading API is an authenticated order workflow, not public leaderboard discovery; no trading keys are requested.
- Exchange discovery ranks remain separate from independently verified ranking. Verified ranking and live copy execution remain disabled.


## 2026-12-18 — Protected notification outbox monitoring API (PR #23 merged)

- PR: https://github.com/russer111/test-connection/pull/23
- CI run `50186174570` passed on exact head `926b72ab46b9e36c1d407145a6392b8d5768bfb3`: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation, Docker build and smoke test.
- Squash merge commit: `1b29aa22099d358413088d770e54a6f5f7759f67`.
- Adds `GET /v1/admin/notifications/outbox`, protected by the same `ADMIN_API_TOKEN` guard.
- Returns aggregate pending/sending/sent counts, oldest queue timestamps, event type, attempts, leases, retry timestamps and generic error codes.
- Does not expose message text, fault signatures, Telegram token or chat ID; response is private/no-store.
- Supports bounded status filtering and is disabled until a strong admin secret is provisioned. No token provisioned and no deployment.


## 2026-12-18 — Notification outbox retention and recent-event monitoring (PR #24 merged)

- PR: https://github.com/russer111/test-connection/pull/24
- CI run `50186982837` passed on exact head `59ec0e8fbc3476aa49c9635fde33bde6bb3e9b39`: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation, Docker build and smoke test.
- Squash merge commit: `1f7bb8c3e80e0c5f5958c0978a863bbcff20cce1`.
- Admin outbox API now returns newest matching events first.
- Watchdog prunes only sent notification events older than 90 days once daily. Pending and sending events are never removed by retention.
- Added tests for retention boundaries, preservation of pending events and newest-first retrieval.

## 2026-12-18 — Crypto research news sources (PR #25 merged)

- PR: https://github.com/russer111/test-connection/pull/25
- Initial CI run `50194541731` failed on two tests: the source registry expected 11 entries while CFTC was only documented (not configured), and a recent-news test used a fixed fetch timestamp outside the 24-hour query window.
- Corrected by adding the CFTC regulator feed as disabled pending availability verification, and using the current fetch time in the recent-news storage test. No production behavior was weakened to satisfy the tests.
- CI run `50195794988` passed on exact head `bbec51d31be28b8240e6b8b3e2e5f5213979fe1f`: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation and Docker build/smoke test.
- Squash merge commit: `611363c5adc3c044b0bc5a200bcebd0ea9a1bdb5`.
- DeFiLlama Research and Coin Metrics remain enabled as editorial/analytics sources. SEC and CFTC regulator feeds remain disabled; SEC requires an operator-identifying compliant User-Agent and CFTC availability must be rechecked.
- Feed URLs were configured but not confirmed by live feed retrieval in this work session. Source provenance does not change risk thresholds or enable trading.

## 2026-12-18 — Hyperliquid vault coverage in immutable reconciliation audits (PR #26 merged)

- PR: https://github.com/russer111/test-connection/pull/26
- CI run `50196706704` passed on exact head `93adf56b9bac02c0be68ce40b47a8736550a7a33`: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Docker Compose validation and Docker build/smoke test.
- Earlier test iterations caught a fixture mismatch: the collector test fake returned an untyped vault object without the real `equities` structure; the fixture was replaced with typed `HyperliquidVaultDiscovery` / `HyperliquidUserVaultEquities` data and the family-account assertions were corrected to validate both accounts.
- Squash merge commit: `03f39d57bd577791f16543b2b56b1effce73cbcc`.
- Each stored reconciliation audit now includes a separate `vault_coverage` object built from the same collection cycle's non-funding ledger and vault-discovery results.
- The object records current user vault equity, position count, detail completeness/user matches and vault event/current-position coverage. Current-position matching is not historical proof; vault event amounts are not reconciled to equity movements.
- Vault event reconciliation, verified returns and trader ranking remain explicitly false. Missing data stays visible; no substitution with later snapshots occurs.
- No live Hyperliquid account addresses are configured; no production collection, deployment, APK or capital operations.

## 2026-12-18 — Per-source news feed health and freshness (PR #27 merged)

- PR: https://github.com/russer111/test-connection/pull/27
- CI run `50197965937` passed on exact head `687383a82321295702278467550c49b01857e2f1`, including SQLite/PostgreSQL tests, lint, migration-head assertion, shell/portal syntax, encrypted backup/restore and Docker Compose smoke test.
- Squash merge commit: `b9f01bac45428782dfc7f7c827ac80f849869943`.
- Added migration `0018_news_source_health` and per-enabled-feed poll records: attempt time, HTTP status, parsed item count, latest publisher timestamp and bounded error code.
- A failed poll no longer erases the last successful timestamp, last successful item count or last observed publisher timestamp. Out-of-order delayed poll writes cannot regress newer source state.
- Added `GET /v1/news/sources` with `healthy`, `degraded`, `stale` and `unknown` states; default freshness threshold 900 seconds, bounded to 60–86400 seconds.
- Health persistence is isolated from article ingestion and Telegram delivery; if health persistence fails, alerts can still be delivered and the collector heartbeat is marked degraded.
- Feed health measures retrieval/parsing availability only; it does not prove publisher truth, feed completeness or the absence of relevant news.
- No production deploy, live Telegram, APK or capital operations.

## 2026-12-18 — News source health visible in the portal (PR #28 merged)

- PR: https://github.com/russer111/test-connection/pull/28
- CI run `50198815876` passed on exact head `e8e6ec33893d17e6414b09bb5c12086b5339cddf`, including Python tests, lint, portal JavaScript syntax, encrypted backup/restore, Docker Compose validation and Docker build/smoke test.
- Squash merge commit: `165b5170250fd345d33c30f47ae47a2774e8ebcf`.
- The crypto news section now shows per-feed healthy/degraded/stale/unknown states, last attempt and last successful poll, HTTP status, last successful item count, latest publisher timestamp and bounded error code.
- The portal fetches source health independently from article content and treats health-endpoint failure as unknown rather than preserving old green indicators.
- Publisher-controlled strings are rendered with DOM text nodes/textContent; no feed HTML is injected.
- No risk threshold, kill-switch or trading behavior is affected.



## 2026-12-18 — Исправление market-flow analytics, проверка CI №931

### Результаты промежуточного CI
- CI №930, run ID `50279803990`, commit `add9e2770210529a144c10af6d9a6ea8278d4a93`, завершился с `failure`.
- Причина: один API-тест ожидал свежий order-book sample в первом бакете, хотя при переходе через минутную границу снимок корректно оказывался после конца исторического бакета и исключался правилом no-look-ahead. Остальные 454 теста прошли.
- Это была ошибка тестовой фикстуры/ожидания, а не повод ослаблять временную проверку в production-коде.

### Исправления, сохранённые в GitHub
Коммит: `50d445fc3ca0a6d5862933f1ea1a2bbb98f01c0f`
Файлы:
- `src/bot/market_flow_analytics.py`
- `tests/test_market_flow_analytics.py`
- `tests/test_api.py`

Изменения:
1. Аналитика теперь извлекает imbalance из фактической структуры сохранённого order-book payload: `depth_usd["0.5"]["imbalance"]`, сохраняя поддержку прежнего нормализованного поля `depth_imbalance`.
2. Значения spread/imbalance проходят проверку конечности; отрицательный spread и imbalance вне диапазона [-1, 1] не выдаются как валидные метрики.
3. Возраст снимка сравнивается с порогом по точной дробной длительности, без прежнего усечения до целых секунд. В API возраст отображается с точностью до миллисекунд.
4. Добавлены тесты реальной persisted-структуры глубины и точной границы freshness: ровно 20.000 секунд — fresh, 20.001 — stale.
5. API-тест обновлён так, чтобы проверять согласованный свежий бакет, не предполагать, что первый бакет обязательно текущий, и использовать более ранний снимок, не создающий ложного look-ahead.

### Проверка
- CI №931, run ID `50280095836`, на точном HEAD `50d445fc3ca0a6d5862933f1ea1a2bbb98f01c0f`: `success`.
- Успешны все шаги: SQLite/PostgreSQL tests, lint, shell syntax, portal JavaScript syntax, encrypted backup/isolated restore, Docker Compose validation и Docker Compose build/smoke test.
- Все 16 шагов job `test` завершились с `success`.
- Ссылка: https://github.com/russer111/test-connection/actions/runs/50280095836

### Следующий этап аудита
Продолжить проверку временных границ и качества выборки, пропусков trade IDs, пустой/будущей истории, устаревших и несинхронизированных L2-снимков, а также поведения API при неполных данных. Эти показатели остаются исследовательскими и не становятся торговыми сигналами автоматически. Live execution выключен.


## 2026-12-18 — SQLite timestamp integrity and collector-to-storage sequence fix

### Additional audit findings
- Проверка SQLite показала важный нюанс: SQLite при round-trip для SQLAlchemy `DateTime(timezone=True)` возвращает naive datetime, хотя значения были записаны как UTC. Для point-in-time analytics это могло приводить к отказу обработки сохранённых данных.
- Сверка `run_order_book_symbol` с `MarketStore.save_order_book_sample` выявила несовпадение имени поля: collector записывает `last_update_id`, а storage ожидал `lastUpdateId`. Это могло блокировать запись sequence-синхронизированных L2-снимков.
- Дополнительно выровнено определение raw-L2 depth imbalance: используется та же полоса ±0.5% от mid, что и в сохранённой метрике `depth_usd["0.5"]`, вместо произвольных первых 20 уровней.

### Исправления и коммиты
1. Коммит `42043296302505f2fb6742248f6d12cb58e087c4`:
   - `src/bot/storage.py`: UTC timezone восстанавливается после SQLite read-back для aggregate trades и order-book samples; также для latest order-book sample.
   - `tests/test_storage.py`: тесты timezone round-trip для сделок и снимков стакана.
   - `src/bot/market_flow_analytics.py`: raw L2 imbalance рассчитывается в полосе ±0.5%.
   - `tests/test_market_flow_analytics.py`: fixture проверяет включение границ полосы и исключение уровней за её пределами.
   - CI №933, run ID `50280845551`: `success` на точном commit `42043296302505f2fb6742248f6d12cb58e087c4`.

2. Коммит `0061dda269c67dd89302e2182d4184a7fba8512b`:
   - `src/bot/storage.py`: сохранение L2 sample принимает оба формата sequence ID — `lastUpdateId` и `last_update_id`; отсутствие обоих значений приводит к явной ошибке валидации.
   - `tests/test_storage.py`: round-trip test использует именно snake_case поле, которое формирует collector.
   - CI №934, run ID `50281195216`: `success` на точном HEAD `0061dda269c67dd89302e2182d4184a7fba8512b`.
   - Все шаги CI №934 прошли: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Docker Compose validation и build/smoke test.

### Текущий статус
- Point-in-time analytics остаётся read-only и исследовательской.
- Freshness сравнивается без усечения дробных секунд; sample старше 20 секунд не может стать fresh из-за округления.
- L2 spread/depth imbalance согласованы с фактической структурой сохранённых данных.
- SQLite timestamp round-trip и collector/storage sequence field проверены CI.
- Live execution выключен. Никаких реальных ордеров, плеча или заёмных средств не добавлено.

### Следующие проверки
Продолжить интеграционный аудит от collector до API: проверить реальное формирование и запись L2 payload, coverage при пустой/ограниченной истории, временные границы и корректное отображение unknown/stale/incomplete. Перед использованием показателей в стратегиях потребуются длительные replay/backtests, out-of-sample и paper validation.


## 2026-12-18 — Расширение исторического окна L2 и успешный CI №936

### Изменение
- Коммит: `32fca9eb3add58417859a1af8286d23b77a53dee`.
- `src/bot/api.py`: endpoint `GET /v1/market/flow-analytics/{symbol}` теперь запрашивает до 2 часов order-book samples с лимитом 500, чтобы исторический первый минутный бакет мог получить допустимый point-in-time снимок, предшествующий началу trade window.
- `tests/test_api.py`: добавлена проверка фактических аргументов запроса к FlowStore — `hours=2`, `limit=500`.
- Правило fail-closed сохранено: если подходящего снимка нет, контекст остаётся unknown; более поздние снимки не используются.

### Проверка
- CI №936, run ID `50282816969`, завершился со статусом `success` на точном HEAD `32fca9eb3add58417859a1af8286d23b77a53dee`.
- Job `test` завершился успешно.
- Ссылка: https://github.com/russer111/test-connection/actions/runs/50282816969

### Следующий этап
Продолжить интеграционный аудит collector → storage → analytics → API: порядок снимков, выбор самого свежего допустимого снимка без look-ahead, границы freshness, сортировка и ограничение trade history, пустые/будущие/дублирующиеся сделки, gaps и некорректные объёмы. Метрики остаются read-only исследовательскими; live execution выключен.


## 2026-12-18 — Trade history and point-in-time L2 regression tests; CI №938

### Изменения
- Коммит `53f3d288ec2f2f17fcacb95ccac1a27c079169f9`: `tests/test_storage.py` — проверяет, что `get_aggregate_trades(limit=3)` возвращает последние три записи в хронологическом порядке.
- Коммит `31ea09f0029c9764e625bd965acbfef6d2fb50e9`: `tests/test_market_flow_analytics.py` — проверяет выбор самого позднего допустимого L2 snapshot из неотсортированных samples и исключение снимка, попадающего за конец trade bucket (no look-ahead).

### Проверка
- CI №938, run ID `50284162193`, завершился `success` на точном HEAD `31ea09f0029c9764e625bd965acbfef6d2fb50e9`.
- Job `test` завершился успешно. В ходе job успешно прошли SQLite/PostgreSQL tests, encrypted backup/isolated restore и Docker Compose smoke test.
- Ссылка: https://github.com/russer111/test-connection/actions/runs/50284162193

### Следующий этап
Продолжить проверку edge cases trade history и collector → storage → analytics → API: пустая история, дублирующиеся ID, gaps, future/invalid timestamps, некорректные объёмы и unknown/incomplete при недостаточном контексте. Все метрики остаются read-only; live execution выключен.


## 2026-12-18 — Duplicate aggregate-trade protection; CI №940

- Коммит `73d7becde3bba97215f71b8740e7244d9a0b1fb6` добавил защиту от повторного учёта одинаковых `aggregate_trade_id` в market-flow analytics.
- Повторные ID не увеличивают trade count, buy/sell volume или CVD; duplicate counters отражаются на уровне bucket и aggregate, а coverage маркируется `incomplete`. Отрицательные ID отклоняются.
- Добавлены regression tests для duplicate IDs и отрицательных IDs.
- CI №940, run ID `50286553107`, завершился `success` на точном HEAD `73d7becde3bba97215f71b8740e7244d9a0b1fb6`; job `test` — `success`, failed steps отсутствуют.
- Ссылка: https://github.com/russer111/test-connection/actions/runs/50286553107
- Следующий этап: продолжить интеграционный аудит collector → storage → analytics → API и проверку edge cases качества данных. Метрики остаются read-only; live execution выключен.


## 2026-12-18 — CI №942 success

- Журнальный коммит `94971ec7ed4ff52e5d00bbe57e547d69050757d6` прошёл CI №942: run ID `50287178835`, exact HEAD `94971ec7ed4ff52e5d00bbe57e547d69050757d6`, conclusion `success`; job `test` завершился успешно, failed steps отсутствуют.
- В CI выполнены тесты на SQLite/PostgreSQL, проверка конфигурации Docker Compose и build/smoke-test Compose stack.
- Интеграционный обзор collector → storage → analytics → API подтверждает последовательную запись sequence-synchronised order-book summaries, идемпотентную запись aggregate trades и point-in-time отбор L2 snapshot без look-ahead. Это обзор кода, не отдельное runtime-испытание live-коллектора.
- Продолжить API edge-case tests: ограничение истории и truncation, пустые выборки, дубли/конфликтующие replay payloads, future timestamps и некорректные quote quantities. Метрики остаются read-only; live execution выключен.
- CI: https://github.com/russer111/test-connection/actions/runs/50287178835

## 2026-12-18 — Strict aggregate trade ID validation
- CI #944 completed successfully on exact HEAD `dd935d38b1d2296a19c2775189b9c3501992ae6c` (run 50288577218).
- `normalize_aggregate_trade` now rejects non-integer aggregate IDs (floats, booleans, and strings) instead of silently coercing them.
- `MarketStore.save_aggregate_trades` independently validates IDs to prevent bypassing the normalizer.
- Regression tests cover malformed IDs in both the stream normalizer and direct storage API.
- Live execution remains disabled; changes are limited to validation and tests.

## 2026-12-18 — Cross-bucket trade ID gap attribution; CI №946

- Коммит `bd0705fc2ecf1b4c5c73482fc3e7e367909e9a75` исправил attribution пропуска aggregate trade IDs на границе временных bucket: пропуск теперь относится к bucket, в котором появилась следующая сделка.
- Aggregate gap count и bucket-level coverage используют единый хронологический порядок сохранённых сделок; глобальный счётчик сохраняет прежнюю семантику.
- Добавлен regression test: trade ID 10 в 12:00:59 и ID 12 в 12:01:01 должны пометить второй минутный bucket как incomplete, с gap count 1.
- CI №946, run ID `50290631299`, завершился `success` на точном HEAD `bd0705fc2ecf1b4c5c73482fc3e7e367909e9a75`; job `test` завершился успешно, failed steps отсутствуют.
- Ссылка: https://github.com/russer111/test-connection/actions/runs/50290631299
- Метрики остаются read-only исследовательскими; live execution выключен.
- Следующий этап: продолжить интеграционный аудит API и сохранённых market-flow данных, в особенности truncation/limit, пустые выборки и валидацию quote quantities.


## 2026-12-18 — API market-flow regression tests and CI №948

- Пользователь подтвердил продолжение работы («ок»).
- Коммит `cad3f3719dcd45318de7a0c4afba7fe6afb77f5c` добавил regression tests: API сообщает `trades_truncated=true` и `trade_coverage=incomplete` при выборке, достигшей лимита; пустая история возвращает `trade_coverage=unknown`; storage отклоняет нулевые, отрицательные, NaN и Infinity для normalized quote quantity.
- CI №948, run ID `50291740577`, завершился `success` на точном HEAD `cad3f3719dcd45318de7a0c4afba7fe6afb77f5c`. Job `test` завершился успешно; подтверждены SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Docker Compose validation и Docker Compose build/smoke test.
- Дополнительный code review: trade history запрашивается от нижней границы окна включительно, сортируется в хронологическом порядке после выборки последних записей; будущие сделки и будущие L2 samples не используются в исторических расчётах. Новых дефектов в проверенном участке не выявлено.
- Live execution выключен. Метрики остаются read-only исследовательскими.
- CI: https://github.com/russer111/test-connection/actions/runs/50291740577


## 2026-12-18 — CI №949 и строгая обработка decimal input

- CI №949, run ID `50293009358`, завершился `success` на точном HEAD `01f75c1253d3e392f6fba5e24b125cf6b6a5c045`; все этапы job `test` успешны, включая SQLite/PostgreSQL, lint, JavaScript/shell syntax, encrypted backup/isolated restore и Docker Compose smoke test.
- В `save_aggregate_trades` обнаружен узкий крайний случай: нечисловые строки и `None` при Decimal-конвертации могли выдавать низкоуровневое `InvalidOperation` вместо единого `ValueError` API валидации.
- Исправление ограничено преобразованием price/quantity/quote_quantity: `InvalidOperation`, `TypeError`, `ValueError` нормализуются в `ValueError("Invalid normalized aggregate trade")`; добавлены 6 параметризованных regression cases для всех трёх полей.
- Торговая логика и live execution не менялись; live execution выключен.
- CI: https://github.com/russer111/test-connection/actions/runs/50293009358


## 2026-12-18 — CI №950 success и строгая проверка временных меток Binance

- CI №950, run ID `50294070096`, завершился `success` на точном HEAD `17782f2a194aebe9d9b4cdcd09fb26adef849dbd`; все шаги job `test` успешны, включая SQLite/PostgreSQL, lint, shell/portal syntax, encrypted backup/isolated restore и Docker Compose validation/build/smoke test.
- Последующий аудит обнаружил небезопасное преобразование timestamp в `normalize_aggregate_trade`: `int(value)` принимал строки и усекал дробные миллисекунды, что могло незаметно исказить event-time/trade-time.
- `_event_datetime` теперь принимает только неотрицательные целые миллисекунды (bool, float и строки отклоняются); добавлены регрессионные случаи для обоих timestamp-полей.
- Изменение ограничено валидацией входящих публичных рыночных данных; storage, стратегии и торговое исполнение не менялись. Live execution выключен.
- CI: https://github.com/russer111/test-connection/actions/runs/50294070096


## 2026-12-18 — Consistency check for stored aggregate-trade quote value

- После успешного CI №951 продолжен аудит идемпотентности market-data storage. Проверка подтвердила, что одинаковый aggregate-trade ID с идентичным payload игнорируется, а повтор ID с конфликтующими данными отклоняется; эти сценарии уже покрыты тестами.
- Найден дополнительный пробел: storage проверял положительность price, quantity и quote_quantity, но не проверял математическую согласованность `quote_quantity == price * quantity`. Некорректный прямой вызов storage мог сохранить положительный, но неверный quote volume и исказить CVD/flow analytics.
- В `save_aggregate_trades` добавлена проверка точного Decimal equality; regression test подтверждает отказ от несогласованного quote value и отсутствие записи.
- Изменение ограничено валидацией сохранённых рыночных данных; торговые стратегии и live execution не затрагивались. Live execution выключен.
- Предыдущий CI №951: run ID `50294929896`, exact HEAD `efb7d3f2f21603406fc20a5933fd79d13753f438`, conclusion `success`.


## 2026-12-18 — CI №952 failure analysis and replay-validation ordering fix

- CI №952, run ID `50296246994`, завершился `failure` на exact HEAD `85c7d9d67ec9a8777f3848512db59f4e8ce4f386`: 491 тест прошёл, один regression test упал. Сбой был в `test_aggregate_trade_storage_is_idempotent_and_rejects_conflicting_replay`.
- Причина: новая проверка `quote_quantity == price * quantity` выполнялась до lookup существующего ключа. При конфликтующем повторе ID с изменённым quantity и прежним quote_quantity storage выдавал общую ошибку валидации раньше, чем обнаруживал конфликт payload.
- Исправление: проверка согласованности quote quantity перенесена после проверки существующей записи и hash. Поэтому повтор ID с другим payload по-прежнему явно отклоняется как конфликт, а несогласованная новая запись по-прежнему отклоняется до INSERT.
- CI №952: https://github.com/russer111/test-connection/actions/runs/50296246994
- Live execution остаётся выключенным. Следующий CI должен подтвердить исправление на SQLite и PostgreSQL.


## 2026-12-18 — Follow-up correction after CI №953

- CI №953, run ID `50297204590`, завершился `failure`: тот же тест replay/conflict, 491 passed, 1 failed.
- Уточнение root cause: после предыдущего изменения ранняя проверка `quote_quantity != price * quantity` всё ещё оставалась внутри общего блока валидации до lookup существующей записи. Перенос дополнительной проверки ниже не устранил раннее срабатывание.
- Исправление в текущем коммите: удалена ранняя проверка из общего блока; согласованность quote quantity проверяется только после lookup и hash-сравнения существующей записи. Конфликтующий replay будет распознан по payload hash, а новая несогласованная запись будет отклонена до INSERT.
- CI №953: https://github.com/russer111/test-connection/actions/runs/50297204590
- Следующий CI должен подтвердить regression test и полный набор SQLite/PostgreSQL.


## 2026-12-18 — CI №954 success and strict analytics trade-ID validation

- CI №954, run ID `50298579256`, завершился `success` на точном HEAD `c5c3486fa96393c3a6a8bc92cb9df9b429c9afd0`; все 16 шагов job `test` прошли, включая SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Docker Compose validation и build/smoke test.
- Продолжен аудит границы analytics API: `analyze_flow_liquidity` повторно приводил aggregate trade IDs через `int(...)`. При прямом вызове функции это принимало bool, float и строки, несмотря на строгую валидацию нормализатора и storage.
- Добавлена единая строгая проверка ID в analytics: только неотрицательный Python integer; coercion строк, bool и float исключён. Все пути сортировки, дедупликации и gap attribution используют эту проверку.
- Добавлены regression cases для дробных/целых float, bool, строк и `None`.
- Это изменение только качества входных данных аналитики; стратегии, исполнение ордеров и live execution не менялись. Live execution остаётся выключенным.
- CI №954: https://github.com/russer111/test-connection/actions/runs/50298579256
- Следующий CI должен подтвердить regression cases и полный набор проверок.


## 2026-12-18 — CI №955: flaky fixed-time storage test identified and corrected

- CI №955, run ID `50301017747`, завершился `failure` на exact HEAD `968b00314c3ebabdee87f446d4bd216d2a10c602`: 497 passed, 1 failed. Все шесть новых сценариев строгой проверки aggregate trade IDs прошли; единственный сбой — `test_order_book_sample_storage_restores_utc_timezone_on_sqlite_reads`.
- Root cause: тест сохранял order-book sample с фиксированным временем `2026-12-18 12:00:58 UTC`, но запрашивал только последний час. При запуске CI после 13:00 фикстура закономерно выпадала из окна, и тест становился зависимым от времени запуска.
- Исправление ограничено тестом: timestamp образца теперь вычисляется как `datetime.now(UTC) - timedelta(seconds=5)`, сохраняя проверку SQLite UTC round-trip и гарантированно оставаясь внутри часового окна.
- Производственный код order-book storage и analytics не менялся из-за этого сбоя. Live execution остаётся выключенным.
- CI №955: https://github.com/russer111/test-connection/actions/runs/50301017747
- Следующий CI должен повторно проверить полный набор SQLite/PostgreSQL и все operational checks.


## 2026-12-18 — CI №956 success and time-independent storage regression test

- CI №956, run ID `50301244341`, завершился `success` на точном HEAD `4a8ec20fa265e464aaad6b79b6d2049e1661a808`; все 16 шагов прошли.
- Подтверждены SQLite/PostgreSQL tests, lint, shell/portal JavaScript syntax, encrypted backup + isolated restore, Docker Compose validation и build/smoke test.
- Исправлен исключительно flaky test `test_order_book_sample_storage_restores_utc_timezone_on_sqlite_reads`: время order-book sample теперь относительно текущего UTC времени и остаётся внутри запрашиваемого часового окна.
- Строгая валидация aggregate trade IDs в market-flow analytics и все её regression cases прошли в CI №956.
- Дополнительная проверка кода analytics: сортировка сделок и дедупликация используют строгий aggregate trade ID; будущие сделки исключаются; order-book sample допускается только если его timestamp не позже конца соответствующего bucket (для незавершённого bucket — не позже текущего времени). Это подтверждение по коду и CI, не утверждение о полноте исходных рыночных данных.
- Live execution остаётся выключенным.
- CI №956: https://github.com/russer111/test-connection/actions/runs/50301244341

## 2026-12-18 — CI №958: order-book history truncation visibility
- CI run `50307323742` completed successfully for exact commit `25dee80e4e86e6ecf32577ab07af539b014ffade`; all 16 job steps passed, including SQLite/PostgreSQL tests, lint, encrypted backup/isolated restore, Docker Compose validation and build/smoke test.
- The order-book history endpoint now fetches one extra row beyond the requested limit, reports `truncated` and `limit`, and returns only the requested number of rows. Storage permits the extra probe row while retaining the 20,000-row cap plus probe.
- Added API regression coverage confirming that a result exceeding the requested limit is marked truncated and response data remains capped.
- This metadata signals possible truncation; it does not itself provide pagination or guarantee complete historical coverage. Further work should add cursor/time-range pagination before consumers rely on long-range history.


## 2026-12-18 — Order-book history cursor pagination

- CI №959, run ID `50308142953`, завершился `success` на точном HEAD `b46a193baf3e642cb4e8167bd3c455bff1073afa`; все 16 шагов job `test` успешны, включая SQLite/PostgreSQL tests, lint, encrypted backup/isolated restore и Docker Compose build/smoke test.
- В `get_order_book_samples` добавлен необязательный timezone-aware cursor `before`; выборка использует строгое условие `observed_at < before`, UTC-нормализацию и сохраняет хронологический порядок.
- API истории стакана принимает ISO-8601 `before`, отклоняет naive timestamp с HTTP 422, возвращает `next_before` при наличии следующей страницы и выбирает самые новые записи первой страницы. Следующая страница строго старше cursor, поэтому записи не дублируются.
- Добавлены storage/API regression tests для нескольких страниц, отсутствия дубликатов/пропусков и отказа от timezone-naive cursor. Временное окно `hours` остаётся скользящим; пагинация охватывает историю внутри этого окна и существующего retention.
- Изменения read-only: торговое исполнение и стратегии не менялись; live execution остаётся выключенным.


## 2026-12-18 — CI №960: cursor pagination verified

- CI run `50310303674` completed with conclusion `success` for exact commit `f4585ff47bb5b3e44b434f15d57f5446a17170d8`; all job steps completed successfully.
- Passed: dependency installation, SQLite/PostgreSQL test suite, lint, operational shell syntax, portal JavaScript syntax, encrypted backup and isolated restore, Docker Compose validation, and Docker Compose build/smoke test.
- Cursor pagination changes and regression tests are therefore CI-verified on the exact commit. The endpoint remains read-only; no trading execution was enabled.
- CI: https://github.com/russer111/test-connection/actions/runs/50310303674


## 2026-12-18 — Pin order-book history pagination window

- Follow-up review found that recalculating the rolling `hours` cutoff on every page could move the lower boundary while a client paginated, potentially excluding samples near that boundary.
- Added a timezone-aware `window_start` parameter to storage and the history API. The first response returns the fixed UTC `window_start`; clients should send it unchanged with every subsequent `before` cursor. Storage validates it and uses it as the stable lower time bound.
- Added API coverage for returning/preserving the window token and storage coverage that reads older rows against an explicitly pinned window and rejects naive timestamps.
- Retention pruning remains authoritative: a pinned window cannot restore samples already removed by the configured 30-day retention process. Read-only behavior unchanged.


## 2026-12-18 — Independent Paper Portfolio reconciliation

User instruction: continue implementation of independent reconciliation between the append-only Paper Ledger and persisted Paper Portfolio.

Work completed:
- Added `src/bot/paper_reconciliation.py`. The read-only reconciler replays journal events in immutable database-ID order and rebuilds opening cash, fill cash flows, weighted-average-cost positions and realized PnL.
- Validates the single opening deposit, event payload SHA-256, event payload against indexed columns, supported event types, fill amounts, calculated cash deltas, realized PnL and the matching persisted NORMAL risk authorization for every fill.
- Compares rebuilt balances and positions with persisted account state. Missing portfolios and mismatches fail closed. No automatic repair is performed.
- Unrealized PnL is deliberately left unset; it requires independent, timestamped market marks.
- Integrated reconciliation into `PaperExecutionController`. A caller-provided accounting flag alone cannot authorize an entry; the journal must independently reconcile before the controller evaluates risk for a new paper entry.
- Added tests for clean replay, cash and position tampering, altered ledger payload, missing portfolio and controller-level blocking after an accounting mismatch.
- First integration CI run #978 reported 515 passing tests and one stale assertion. The assertion expected the later ledger-write failure, but the new earlier reconciliation gate correctly rejected the unknown strategy portfolio with `accounting_unreconciled`. Updated the assertion.
- Final CI run #980 passed all checks: SQLite/PostgreSQL tests, Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup/isolated restore, Docker Compose validation, and Compose build/start smoke test.
- CI: https://github.com/russer111/test-connection/actions/runs/50320794493
- Code commit at CI validation: `49f914f0655753b694a36627b8b67b48f21387b4`.
- Paper-only remains enforced. No live execution was enabled.

Next engineering step:
- Build a durable long-duration Paper Trading observation harness with run identity, periodic independent reconciliation, restart recovery, explicit timestamped mark provenance, and run-level statistics.
- Continue to prioritize capital preservation and fail-closed behavior. Do not start Freqtrade/Hummingbot or real-money execution until long-duration paper evidence and the missing portfolio-wide capital-protection inputs are complete.


## 2026-12-18 — Durable Paper Trading observation runner

User instruction: continue after independent paper journal reconciliation and build a long-duration Paper Trading observation harness.

Implementation:
- Added `PaperTradingRun` and `PaperRunObservation` persistence models and Alembic migration `0023_durable_paper_runs`.
- Added `src/bot/paper_observer.py` with run start/idempotent recovery, append-only observation cycles, graceful stop, run status, and resumable asynchronous polling loop driven by an injected read-only mark provider.
- Every observation re-runs independent Paper Ledger reconciliation. Incomplete/stale/future-dated/duplicate/unexpected marks, inactive portfolios, accounting mismatches and provider failures block valuation.
- Complete observations persist source/venue/symbol/price-type/timestamp provenance and an immutable equity snapshot in one database transaction. Provider failures record exception type only; no exception messages or credentials are persisted.
- New observation timestamps must be chronological; same-key identical replay is idempotent and changed content is rejected.
- Run-level statistics include observation counts, blocked/complete counts, latest equity, period return and maximum drawdown.
- A persisted RUNNING run can be resumed after process restart by invoking the loop with the same run ID. It is not automatically scheduled by the deployment supervisor yet; real market-data providers have not been connected to this observer.
- Added tests for complete/stale/missing marks, ledger corruption, immutable replay, restart recovery, graceful stop, async scheduled cycles, provider failures and drawdown metrics.
- CI run #995 succeeded after updating the isolated-restore schema assertion from migration 0022 to 0023.
- CI run #997: SUCCESS — https://github.com/russer111/test-connection/actions/runs/50325383827
- Verified: 523 tests passed, Ruff, shell syntax, portal JavaScript syntax, encrypted PostgreSQL backup and isolated restore, Docker Compose validation, and Compose build/start smoke test.
- Tested code commit: `a69ca17d74b4ef6f9d44a8042c0e718bc54efe6a`.
- All execution remains paper-only. No live trading path was enabled.

Next:
- Integrate trusted read-only market-data adapters into the observer, with explicit provider health and source trust policy.
- Add a supervised deployment schedule and a long-duration soak test with restart/DB-failure injection.
- Keep capital preservation as the primary objective. Do not start Freqtrade/Hummingbot or real-money execution until long-duration evidence and portfolio-wide capital protection are complete.


## 2026-12-18 — CoinGecko Paper Observer integration

User approved continuing implementation. Added a supervised, opt-in adapter from the public CoinGecko API into durable Paper Observer marks. It reads the current virtual portfolio's open positions and requires an explicit one-to-one CoinGecko asset-ID mapping; it does not guess IDs from tickers. The adapter rejects stale cache, incomplete ID coverage, symbol/ID mismatch, invalid prices and stale/future provider timestamps. Provider errors become blocked observation cycles through the existing observer loop.

FastAPI lifespan now starts and gracefully cancels the observer scheduler when explicitly enabled. The observer and older valuation scheduler cannot run simultaneously, avoiding duplicate equity snapshot streams. All new observer environment settings default to disabled. No live trading capability was introduced.

Added tests for adapter identity, freshness, stale response, missing mapping and disabled-by-default configuration. CI #1005 was triggered; final status still pending at the time of this transcript update. Next: verify CI, then conduct a controlled paper-only run and long-duration restart/DB-failure soak. Capital preservation remains the priority; live execution remains disabled.


## 2026-12-18 — CoinGecko Paper Observer CI verification

- Checked GitHub Actions run #1009 after the provider-ID normalization test correction.
- Final result: SUCCESS. 532 tests passed across SQLite/PostgreSQL; Ruff, shell/portal syntax, encrypted PostgreSQL backup and isolated restore, Docker Compose validation, and Docker build/start smoke tests all passed.
- The only test warning was an upstream Starlette/httpx deprecation notice; it did not fail CI.
- Docker smoke response confirmed `read_only_paper` mode and `live_execution_enabled=false`.
- Reviewed the storage position query and sell-close path: a position is deleted when its quantity reaches zero; the observer's portfolio scan therefore targets remaining open positions.
- A persistent controlled observer cycle has not yet been run. CI's smoke environment did not establish the presence of a dedicated ACTIVE paper portfolio, so no persistent observer has been enabled or claimed as tested.
- Next: provision/identify a dedicated isolated ACTIVE paper portfolio, run controlled DEMO cycles, then perform restart and database-failure soak tests. Continue to prohibit real-money execution until all risk gates and a separate explicit user decision.


## 2026-12-18 — End-to-end Paper Observer test passed

- Added commit `b99e8d6bb947f8058ee215179fed1753d7032963` with a disposable SQLite integration test.
- The test created a virtual BTC position through the risk-gated paper controller, used a deterministic fresh CoinGecko-shaped quote through the actual adapter, persisted one observer cycle and equity snapshot, closed/reopened SQLite, and verified recovery of the durable RUNNING run and equity history.
- CI #1013 passed: 533 tests, Ruff, shell/portal syntax, encrypted PostgreSQL backup and isolated restore, Docker Compose validation, and Docker build/start smoke tests.
- This is deterministic integration coverage, not a live CoinGecko API call, persistent deployed observer, or long-duration soak.
- No live execution, wallet, signing or venue order path is enabled. Next gate: a persistent DEMO runtime and extended soak with restart/database-failure injection; independent off-site Git backup and complete portfolio-wide capital protection remain outstanding.


## 2026-12-18 — Paper Observer telemetry implementation

- Extended the authenticated Paper Observer status service with bounded recent observation retrieval, full-run completion counts, scheduler heartbeat classification, and latest complete-cycle quote freshness/mark-age telemetry.
- Added test coverage for recent-window limits, heartbeat health, fresh marks and API output. The API remains authenticated, no-store, and read-only.
- The status service still computes historical equity/drawdown from persisted snapshots; the recent observation payload window is bounded. The newest CI run is pending after the implementation commits.
- No persistent DEMO observer was enabled, no long-duration soak was performed, and no real-money execution path was enabled. Next gate remains controlled isolated DEMO runtime and extended restart/data-gap soak after CI verification.


## 2026-12-18 — Paper Observer telemetry CI #1028 verified

- CI #1028 (`50332679493`) passed for telemetry documentation/code commit `99fbdcf533c8dac1e97377d029e3118266c99ee9`.
- SQLite/PostgreSQL tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Docker Compose validation and Docker build/start smoke checks all passed.
- No persistent DEMO observer or long-duration soak has been started. The next step is a dedicated isolated ACTIVE paper portfolio and persistent DEMO runtime, followed by controlled restart/data-gap/failure testing. Real execution remains disabled.


## 2026-12-18 — Atomic Paper Observer rollback test and CI #1032

- Added failure injection at the immutable equity snapshot insert boundary. The regression test confirms transaction atomicity: observation persistence, blocked-cycle counter update, and equity snapshot are all rolled back when snapshot insertion fails.
- CI #1032 (`50334250849`) passed on commit `86ad973487726ee7a2e34533837836b5f1064b92`. SQLite/PostgreSQL tests, Ruff, shell and portal JavaScript syntax, encrypted PostgreSQL backup/isolated restore, Docker Compose validation, and Docker build/start smoke checks passed.
- This also closes the earlier pending CI status for the Paper Observer telemetry documentation/code path. It does not demonstrate a persistent DEMO soak, real external-feed session, profitability, or production readiness.
- Next step: prepare a separately isolated persistent DEMO runtime and named ACTIVE paper portfolio, then run controlled restart, data-gap, stale-feed, provider/database-failure soak tests. Do not enable the observer against an unknown portfolio. Live execution remains disabled.
- Independent off-site Git backup remains outstanding and must be separately established and verified.


## 2026-12-18 — Paper Observer streamed equity-history optimization and CI #1036

- Replaced loading the full set of historical equity snapshot ORM rows with streaming scalar reads of `equity_usd`, retaining full-history period return and maximum-drawdown calculations while reducing in-memory object materialization.
- Added regression coverage showing that full-history metrics remain correct when only a smaller recent-observation window is requested.
- CI #1036 (`50337750492`) passed on commit `6922fe52289c9b06d040fbc7ce0a9eba8345bc6b`; SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup and isolated restore, Compose validation, and Docker build/smoke checks all passed.
- This remains automated CI verification, not a persistent DEMO soak or evidence of live-feed reliability, profitability, or production readiness. Observer remains disabled by default; real execution remains disabled.
- Next gate: provision/verify an isolated persistent DEMO runtime and explicitly named ACTIVE virtual portfolio, then conduct controlled long-duration restart, data-gap, stale-feed, provider-failure, and database-failure tests. Independent off-site Git backup is still outstanding.


## 2026-12-18 — Paper Observer Compose wiring and CI #1038

- Fixed the Docker Compose API service so all six `PAPER_OBSERVER_*` environment settings are explicitly forwarded into the container. This resolves the discovered gap where values in the deployment `.env` file were not automatically injected into the API process.
- The observer remains opt-in: `PAPER_OBSERVER_ENABLED` defaults to `false`; the asset-ID mapping defaults to an empty string and must be explicitly configured for an enabled run.
- Added a regression test that parses `docker-compose.yml` as YAML and checks the exact forwarding expressions for all six settings.
- CI #1038 (`50339328560`) passed for commit `26470761d569c84bc5c745a7f360829001f11c75`. SQLite/PostgreSQL tests, Ruff, shell/portal syntax, encrypted backup and isolated restore, Compose validation, and Docker build/start smoke tests all passed.
- This confirms the wiring and automated CI only. No persistent DEMO observer has been enabled and no long-duration soak or live provider session has been run. No strategy profitability or production readiness is established; live execution remains disabled.
- Next: prepare a dedicated persistent DEMO runtime/database and named ACTIVE virtual portfolio, then run controlled extended restart/data-gap/stale-feed/provider/database-failure tests. Independent off-site Git backup remains outstanding.


## 2026-12-18 — CI #1039 and isolated DEMO runtime preparation

- CI #1039 (run ID `50339758883`) completed successfully for docs commit `89f0352a6fccdf43f04afa59a7a8e7014221616d`. SQLite/PostgreSQL tests, Ruff, shell/portal syntax, encrypted PostgreSQL backup and isolated restore, Docker Compose validation, and Docker build/start smoke tests passed.
- Began the next phase by preparing a separate persistent DEMO Compose topology: dedicated PostgreSQL volume, migrations and API only, localhost-only API binding, no general collectors, and observer disabled by default.
- Hardened first-time Paper Observer startup so an ACTIVE named virtual portfolio and exact CoinGecko ID coverage are validated before a durable RUNNING run is created. This avoids orphan runs caused by invalid initial setup.
- Added tests for portfolio preflight and DEMO Compose isolation. Pending CI verification for these new changes.
- No DEMO runtime has yet been launched, no portfolio has been provisioned, no external feed soak has been performed, and no real-money execution has been enabled.


## 2026-12-18 — CI #1040 passed; isolated DEMO smoke coverage added

- Verified CI #1040 (run ID `50341269092`) completed with SUCCESS for commit `41dcbeb2ac8a0e2d172b9058877612f193b42061`; all 25 job steps passed, including SQLite/PostgreSQL tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation and main stack Docker build/start smoke test.
- Added separate CI steps to validate and build/smoke-test the isolated DEMO Compose stack. The disposable CI test checks localhost binding, its dedicated persistent-volume definition, database migration revision, API health/readiness, expected service topology, and that Paper Observer is disabled.
- CI cleanup destroys only the temporary runner's DEMO volume. No persistent user DEMO deployment, named portfolio or long-duration soak has been created.
- Next: wait for CI verification of the new workflow. Then inspect available runtime access and proceed with explicit DEMO provisioning only if authorized; preserve capital-first, paper-only constraints.


## 2026-12-18 — Railway DEMO provisioning and first successful deployment

- After user approval, committed the staged Railway patch for the existing project. Provisioned PostgreSQL with an attached persistent volume and the API service in the `development` environment, region Amsterdam.
- PostgreSQL deployment `2428bb2d-89dd-4ead-8ca5-108560d6038d` and API deployment `a0813f06-68a6-4b34-9d35-562331365369` both reached `SUCCESS`; Railway reports both services `Online`, one running replica each, no warnings and no failed deployments.
- API uses repository `russer111/test-connection`, branch `foundation/modular-bot`, commit `8b6e3ac74af6093d338771f68a84e11d403e762d`. Runtime logs show Alembic upgrades through `0023_durable_paper_runs`, FastAPI startup completion and Uvicorn listening on the assigned port.
- Paper Observer is disabled. No ACTIVE virtual portfolio, market-data ID mapping, long-duration soak or trading execution has been started. No public domain was created; API public access is intentionally not enabled yet.
- Next: verify health/readiness and DB connectivity through an appropriate controlled check; establish and test a backup/restore policy for this new persistent DB; keep data collection read-only; only then configure a named virtual portfolio and commence a controlled soak. Independent off-site Git backup remains outstanding.


## 2026-12-18 — Binance aggregate-trade continuity hardening and CI #1048

- Reviewed the existing Binance Spot aggregate-trade collector, normalizer, bounded flow window, and immutable trade storage; no second collector was created.
- Found that sequence gaps were tracked only in process memory and did not survive collector restarts or reliably affect the service heartbeat.
- Added `get_latest_aggregate_trade_id(symbol)` and resume the in-memory sequence check from the highest persisted ID. A gap across a restart is now detected on the first new event.
- New streams without a persisted baseline remain `warming_up` until sequential IDs confirm continuity. Missing IDs, out-of-order events, or dropped in-memory events mark the collector heartbeat `degraded`; a healthy heartbeat is emitted only after sequence continuity is established.
- Added regression tests for warm-up, restart continuity/gaps, invalid persisted baselines, heartbeat degradation, and storage high-water lookup.
- Commit: `af8c8bbc393e094ec222e4deeec619ee249a3d6c`. CI #1048 (run ID `50360291520`) passed: 555 tests on SQLite/PostgreSQL, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke. One upstream Starlette/httpx deprecation warning remains non-blocking.
- Verification boundary: deterministic tests and disposable CI containers only. No live Binance feed soak was run, Railway market collectors remain off, Paper Observer remains disabled, and real-money execution remains disabled.
- Next: harden Binance kline parsing and validate candle timestamp/order/gaps/OHLCV consistency before enabling any persistent market ingestion.


## 2026-12-18 — Binance kline quality validation and CI #1050

User instruction: continue development after Binance aggregate-trade restart-continuity hardening.

Work completed:
- Inspected the existing Binance kline provider, collector integration and tests; retained the existing data path rather than adding a second candle collector.
- Hardened candle parsing: validate integer-like nonnegative open/close timestamps (reject bool), interval alignment for minute/hour/day/week/month boundaries, exact close boundary, strict chronological ordering and unique open times.
- Validate positive OHLC prices and internal high/low relationships; validate finite nonnegative base and quote volumes and nonnegative integer trade counts.
- Added candle continuity analysis. Gaps are reported as incomplete coverage; overlaps and out-of-order sequences are rejected. The collector marks the candle source degraded and records a symbol-specific gap count.
- Added regression tests for inconsistent OHLC, incorrect close time, duplicate opens, missing interval/overlap, and negative volume.
- Code commit: `7575f57e325200d6dcf3ea8be321ca1fc01d1f90`.
- CI #1050 run ID `50362307845` completed with SUCCESS: SQLite/PostgreSQL tests, Ruff, shell and portal JavaScript syntax, encrypted PostgreSQL backup/isolated restore, main and isolated DEMO Compose validation, isolated DEMO build/smoke test, and full Compose build/start smoke test all passed. [Workflow](https://github.com/russer111/test-connection/actions/runs/50362307845).
- Updated README and project status audit to reflect the implementation and CI result.

Important limits and next work:
- This is deterministic automated verification, not a live Binance connection or long-duration soak. No Railway collector was started, Paper Observer remains disabled, and no real-money execution occurred.
- Candle continuity currently evaluates the fetched batch. Before trusting persistent gap detection, compare incoming candles with the last persisted candle for the same symbol/interval and test batch-edge gaps, overlapping fetches and restart recovery.
- Next inspect cross-stream temporal alignment between candles, aggregate trades and order-book samples, plus stale-feed/degraded-heartbeat propagation. Keep all collection read-only and preserve the capital-first, paper-only policy.


## 2026-12-18 — Binance candle batch-boundary continuity and CI #1054

- Extended `analyze_kline_continuity` to compare each fetched candle batch with the latest persisted candle for the same symbol and interval. The check handles SQLite naive UTC datetimes, valid overlapping fetch windows, gaps across the persisted/fetched boundary, and stale batches older than persisted data.
- The collector now reads the latest stored candle before evaluating continuity; boundary gaps mark the relevant source `degraded`, while stale fetched batches mark the source `error`.
- Added regression tests for a persisted-to-incoming boundary gap, contiguous overlapping batches with SQLite-style naive timestamps, and stale incoming batches.
- Code commit: `c0d09e37b8d1467bb310598b387156aeac89760`.
- CI #1054 (run ID `50364058171`) completed with SUCCESS. SQLite/PostgreSQL tests, Ruff, shell and portal JavaScript syntax, encrypted backup/isolated restore, main and isolated DEMO Compose validation, isolated DEMO smoke, and full Compose build/start smoke all passed.
- Verification boundary: deterministic tests and disposable CI containers only. No live Binance feed soak was run, no Railway collector was started, Paper Observer remains disabled, and real-money execution remains disabled.
- Next engineering gate: inspect cross-stream temporal alignment and stale/degraded heartbeat propagation across candles, aggregate trades and synchronized order-book samples. Distinguish exchange event time from local receive/sample time; keep collection read-only.


## 2026-12-18 — Aggregate-trade API heartbeat freshness and CI #1057

- Investigated the trade-flow API endpoint after candle batch-boundary continuity verification. Found that the API could report overall `fresh` based on a recent trade even if the collector heartbeat was degraded or stale.
- Changed the response to expose `trade_freshness` separately from overall `freshness`, plus `heartbeat_age_seconds`. Overall status now fails closed for missing heartbeat/timestamp, stale heartbeat (>30 seconds), degraded heartbeat, starting state, and other non-healthy states. A healthy timestamped heartbeat is required before trade age can determine overall freshness.
- Normalized naive SQLite heartbeat datetimes as UTC and aware datetimes to UTC.
- Added regression tests for fresh trade + degraded heartbeat and fresh trade + stale heartbeat. Updated the existing healthy-path endpoint fixture to include a current heartbeat timestamp.
- Code commits: `4cd7550d9c8246ad0ce619be70150811007a23f3` and `40ad0d5f1b2090c9cf316b31dd9e09cffbbb4d08`.
- CI #1057 (run ID `50365673527`) completed with SUCCESS for the latest commit. Workflow: https://github.com/russer111/test-connection/actions/runs/50365673527.
- Verification boundary: automated CI only. No live Binance feed soak, Railway market collector, Paper Observer, or real-money execution was started.
- Next: inspect temporal alignment and stale/degraded health propagation across candles, aggregate trades, and order-book samples, explicitly distinguishing exchange event time from local receive/sample time.



## 2026-12-18 — Exchange-time alignment of order-book context and CI #1060

- Continued the cross-stream temporal-alignment review. Found that `analyze_flow_liquidity` grouped trades by Binance `trade_time` but compared sampled order books to bucket boundaries using local `observed_at`. These are different clocks and can disagree around bucket boundaries.
- Updated the join to use the persisted Binance depth event timestamp `last_exchange_event_time_ms` for bucket eligibility and event-time age. Local sample-capture `observed_at` remains separately reported and is checked against local request time so future local samples are excluded.
- Samples without a valid exchange timestamp, with a future exchange timestamp, or with an exchange event after the bucket end are not used as historical context. Eligible context now exposes `exchange_event_time` and `alignment_basis=binance_exchange_event_time`.
- Bumped analytics algorithm identifier to `flow-liquidity-v2` to distinguish the revised semantics.
- Added regression tests for local/exchange clock disagreement in both directions and for missing timestamps. The first run, CI #1059 on commit `d95a2700f745536e9eb5129763e3d4c4b5a13c6a`, found two existing fixtures without exchange event timestamps; fixed the fixtures and updated the algorithm-version assertion in follow-up commit `5eb4443755027915339a11aadfdff75bbf67e639`.
- CI #1060 (run ID `50367312022`) completed with SUCCESS for `5eb4443755027915339a11aadfdff75bbf67e639`: 567 tests passed, Ruff passed, encrypted backup/isolated restore passed, Compose validation and both DEMO/full-stack smoke checks passed. Workflow: https://github.com/russer111/test-connection/actions/runs/50367312022.
- Verification boundary: deterministic CI only. No live Binance feed soak, Railway collector, Paper Observer, or real-money execution was started.
- Next: inspect stale/future timestamp handling in system health reporting and per-stream heartbeat/source quality. Continue keeping exchange event timestamps distinct from local receive/sample timestamps.



## 2026-12-18 — Future-dated market health timestamps and CI #1062

- Reviewed timestamp handling in `/v1/system/status` and the aggregate-trade flow API. Fixed BTC candle age to use `open_time`, because Binance `close_time` is a scheduled interval boundary that normally lies in the future for the current open candle. Added separate `last_candle_open_time`, `last_candle_close_time`, and `candle_closed` metadata; freshness basis is explicit.
- Future-dated BTC candle opens and THORChain pool observations now report stale/future-dated rather than appearing fresh due to a clamped negative age. Market/news collector heartbeat and aggregate-trade heartbeat checks also reject timestamps more than one second in the future.
- Aggregate-trade API adds `heartbeat_future_dated`; a fresh last trade cannot override an invalid future heartbeat.
- Added tests for future BTC/pool/collector timestamps, a normal in-progress candle with a future scheduled close, and a fresh trade with a future heartbeat.
- Code commit: `782b7ada557df121aaf4d4a1414150870a84beff`.
- CI #1062 (run ID `50368446888`) completed with SUCCESS: 570 tests passed, Ruff and syntax checks passed, encrypted backup/isolated restore passed, Compose validation, isolated DEMO smoke, and full Compose build/start smoke passed. Workflow: https://github.com/russer111/test-connection/actions/runs/50368446888.
- Verification boundary: deterministic CI only. No live market-feed soak, Railway collector, Paper Observer, or real-money execution was started.
- Next: inspect system-level per-stream health reporting and ensure each collector heartbeat remains independently visible beside its sample freshness.



## 2026-12-18 — Per-stream heartbeat/sample health and CI #1066

- CI #1063, which validated the preceding documentation update, completed SUCCESS.
- Continued the system-health work. Added `stream_health` to `/v1/system/status` for the existing BTCUSDT/RUNEUSDT order-book and aggregate-trade streams.
- Each stream now exposes heartbeat status/age/timestamps/error and underlying sample status/age/timestamp separately. A combined status cannot report healthy solely because the latest stored sample is recent when the collector heartbeat is degraded, stale, starting, or unknown.
- The order-book entries in `market_data` also include their own collector heartbeat in the final status calculation.
- Preserved source independence: the global `market_collector` heartbeat remains separately reported and does not automatically downgrade BTC candle freshness when an unrelated source is degraded.
- Added regression tests for fresh order-book/trade samples with degraded stream heartbeats and for unrelated global collector degradation not contaminating BTC candle health.
- Code commits: `c7a22847d2b5a50b9b48508ecc20f15f38c3f72e` (initial API health report), `cc3e11c5cb1fbf1d6572b276ccca6e4a06824df8` (clear combined and component status structure), and `bea2cefb56cabd1c5507b0f5e95d397caa9b7318` (regression tests).
- CI #1066 (run ID `50369948125`) completed SUCCESS. SQLite/PostgreSQL tests, Ruff, shell/portal syntax checks, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke all passed. Workflow: https://github.com/russer111/test-connection/actions/runs/50369948125.
- Verification boundary: deterministic CI only. No live Binance feed soak, Railway collector, Paper Observer, or real-money execution was started.
- Next: reconcile the list of health-reported streams with the actual configured collector set; add further stream entries only for collectors that really exist.



## 2026-12-18 — Configured market-stream coverage and CI #1068

- CI #1067 completed SUCCESS, validating the previous documentation update.
- Reviewed the configured collector symbols and found the health map's BTCUSDT/RUNEUSDT-only coverage did not include ETHUSDT.
- Updated `/v1/system/status` to enumerate order-book and aggregate-trade health from `ORDERBOOK_SYMBOLS` and `TRADE_FLOW_SYMBOLS`; preserved the detailed existing BTC/RUNE reporting. The default lists now explicitly match the existing collector configuration (BTCUSDT, ETHUSDT, RUNEUSDT).
- Added `TRADE_FLOW_SYMBOLS` to `.env.example` and passed both lists to the API service via Docker Compose.
- Added regression test for healthy configured ETHUSDT order-book and aggregate-trade samples/heartbeats.
- Code commit: `c71191a71b69f2f281bd256c1091833e87dd5628`.
- CI #1068 (run ID `50371874228`) completed SUCCESS. Workflow: https://github.com/russer111/test-connection/actions/runs/50371874228.
- Verification boundary: deterministic CI only. No live Binance feed soak, Railway collector, Paper Observer, or real-money execution was started.
- Next: check stream naming and configuration parity at the collector/service boundary, then proceed to longer-running DEMO data-quality validation only after all configured sources are accounted for.



## 2026-12-18 — Auxiliary collector heartbeats and CI #1070 / #1072

- Reviewed Compose configuration: OKX Copy Trading is enabled on a six-hour schedule by default; Hyperliquid also runs on a six-hour schedule but has no configured scope when HYPERLIQUID_ACCOUNTS is empty.
- Added heartbeat lifecycle reporting to the existing OKX and Hyperliquid collectors. Both record **starting** before collection, **healthy** only after a fully clean cycle, and **degraded** for partial source/audit failures or exceptions. Last-success timestamps advance only on clean cycles.
- Added a 30-second keepalive across the scheduled idle interval and during long collection runs. The API treats a heartbeat older than 90 seconds as stale. This prevents a six-hour scheduled interval from making an otherwise running service appear dead.
- Added auxiliary_collectors to /v1/system/status, exposing configured/disabled/not-configured state, refresh interval, heartbeat age, last success, and last error for OKX and Hyperliquid. Hyperliquid without configured accounts is explicitly not_configured.
- Wired collector configuration into the API container and aligned the OKX loop-enable flag across API and collector. Added tests for partial results, status reporting, unconfigured Hyperliquid, and unavailable storage.
- Code commit 58574f13a0ba2d3c030202443d2a206f8b7c4da1 implemented the feature. CI #1070 (run ID 50375044206) passed all stages with 577 tests. The full-stack CI smoke observed OKX upstream request failures; the API correctly reported degraded, not healthy.
- A follow-up test for database-unavailable status initially failed because its fake store lacked the is_sqlite attribute required by app startup (CI #1071). The test fixture was corrected to subclass MarketStore; no production-code failure was identified in that test result.
- Follow-up commits c4de57374bde9a8fd4da1a31d1c128781be66c5a and f78a27401cb404b08e33b4eb504cc94a3eff29c2 hardened storage-unavailable status and corrected the fixture. CI #1072 (run ID 50375770210) completed SUCCESS: 578 tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke all passed.
- No Railway deployment or live collector activation was performed. Hyperliquid remained not configured in the smoke environment. No Paper Observer, market-data soak, or real-money execution was started.
- Next: inspect the auxiliary health payload and continue controlled DEMO data-quality checks; do not activate Railway collectors or Paper Observer without separate approval.



## 2026-12-18 — Market-flow quality and source-health audit (CI #1074 / #1076)

- CI #1074 passed with 585 tests. During further review, hardened `analyze_flow_liquidity` to validate every accepted trade before duplicate suppression: price and quote quantity finite/positive; aggressor side exactly buy/sell. Added tests for zero/negative values and malformed duplicate replay.
- Added API `source_health` to `/v1/market/flow-analytics/{symbol}`, covering aggregate-trade heartbeat/freshness/coverage/gaps/duplicates/truncation and order-book heartbeat/latest sample freshness/synchronization.
- Incomplete or truncated flow is no longer labelled fresh; no trade rows are unknown; a degraded heartbeat remains degraded even when the data window contains no trades.
- CI #1075 was superseded and cancelled by a follow-up status correction. CI #1076 (run ID 50379292395) passed: 588 tests, Ruff, shell and portal syntax, encrypted backup/restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.
- Confirmed architectural separation: Paper Observer currently performs CoinGecko-backed mark-to-market valuation only; it does not consume trade-flow/order-book data as a strategy signal. PaperExecutionController still receives the `market_data_fresh` flag from its caller; an automatic typed link to stream-health evidence is not implemented yet.
- The new source-health API is observational only and does not authorize execution. No Railway deployment, collector activation, Paper Observer run, or real-money execution was performed.
- Next gate: implement a typed fail-closed market-data evidence contract for the controller, covering configured streams, heartbeat/sample age, continuity/truncation, and sequence synchronization. Test missing/stale/degraded/future/partial/healthy states before considering any Paper Observer or strategy activation.



## 2026-12-18 — Typed market-data evidence gate (CI #1085)

- Added `MarketDataQualityReport` parser for BTCUSDT system status and flow analytics. It requires fresh BTC 1m candles, healthy aggregate-trade/order-book streams and heartbeats, fresh samples, contiguous/non-truncated trade coverage, zero gaps/duplicates/future trades, synchronized book, and fresh latest bucket context.
- The report is BTCUSDT-only for now. Missing, stale, degraded, future-dated, partial, truncated, or mismatched inputs produce a blocked report with stable reason codes.
- Replaced the caller-supplied `market_data_fresh` boolean in `PaperRiskContext` with a typed `market_data_quality` report. Risk Runtime no longer accepts a free-form market-data boolean; it derives freshness only from a healthy typed report and persists the report/reasons in the risk event.
- A missing or wrong-type report blocks. `to_payload()` explicitly says `execution_authorized=false`.
- CI #1080 exposed remaining test fixtures using the old context field; CI #1082/#1083 exposed direct test callers still passing the old boolean and an outdated reason assertion; CI #1084 found one unused import after 600 tests passed. All were corrected.
- CI #1085 (run ID 50381860080) passed: 600 tests, Ruff, shell/portal syntax, encrypted backup/restore, Compose validation, isolated DEMO smoke, and full Compose smoke.
- No production strategy currently fetches both API payloads and builds the report automatically. The separate market observation price is not yet cryptographically/structurally bound to this evidence. That remains the next integration gate.
- No Railway deployment, collector activation, Paper Observer run, market-data soak, or real-money execution was performed.
- Next: build a read-only evidence-provider adapter, bind its evidence to the exact BTC market observation/quote identity, then run a controlled DEMO soak with execution disabled.



## 2026-12-18 — Read-only market-data evidence provider (CI #1087)

- Added `MarketDataEvidenceProvider`: injected async fetchers retrieve system status and flow analytics sequentially, then create one typed BTCUSDT quality report.
- The adapter owns no network client, base URL, credentials, or API token. Callers must supply the authenticated/internal fetchers.
- Either fetch can fail independently; the other is still attempted. Any fetch failure creates a blocked report with an explicit reason code. No missing or failed source can be treated as healthy.
- Added tests for success, one-source failure, and both-source failure. CI #1087 (run ID 50382936933) passed: 603 tests, Ruff, shell/portal syntax, encrypted backup/restore, Compose validation, isolated DEMO smoke, and full Compose smoke.
- Remaining gate: bind this evidence to the exact venue/symbol/quote, bid/ask, source timestamp and observation identity used by the strategy; then run a supervised read-only DEMO soak.
- No Railway deployment, collector activation, Paper Observer run, market-data soak, or real-money execution was performed.




## 2026-12-18 — Exact market-observation binding and CI #1096 / #1097

- Continued the market-data quality integration after CI #1095 passed. Bound the BTCUSDT quality report to the exact Paper market observation and the underlying Binance Spot quote: venue/provider, strategy instrument, source symbol, USDT quote currency, bid/ask, local capture time, and exchange event time.
- Added strict revalidation at bind/use time. Missing or stale/future timestamps, source/provider/symbol mismatch, quote-currency mismatch, changed bid/ask, changed capture/event time, wrong report symbol, and observation reuse all fail closed.
- The complete market observation receives a canonical SHA-256 fingerprint covering venue, symbol, observed timestamp, bid/ask/last, and metadata. This is a deterministic integrity binding, not an exchange-authenticity signature.
- Risk Runtime retains and journals the bound evidence. PaperBroker requires that evidence to match the exact market argument; the paper-ledger bridge reaches the same broker guard before persisting a fill.
- CI #1096 (run ID 50387969782) passed with 606 tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke, and full Compose build/start smoke.
- A follow-up review added a hard BTCUSDT report-symbol check and regression. CI #1097 (run ID 50388631133) also passed with 606 tests and all workflow stages.
- The isolated full-stack CI smoke attempted Binance WebSocket connections but the GitHub runner received HTTP 451; the health API correctly showed degraded/unknown streams. This is not a successful live-feed soak and does not prove access from Railway or the user's network.
- No Railway deployment/configuration was changed. No persistent collectors or Paper Observer were activated. No real-money execution occurred.
- Next: review the persisted observation evidence, then implement a supervised read-only DEMO observation/soak path that records source health/rejections without fills. Do not start it on Railway or activate Paper Observer without separate approval.




## 2026-12-19 — Binance depth identity hardening and DEMO integration audit

### Пользователь
ок

### Ассистент
Продолжена разработка после успешного CI #1113. Повторно проверена связка компонентов:
- Binance collector сохраняет синхронизированный стакан и aggregate trades в хранилище.
- `MarketDataEvidenceProvider` получает system status и flow analytics через внедрённые fetch-функции, проверяет качество и возвращает отчёт с привязанным `market_observation`.
- `PaperExecutionController` проводит только явно переданное намерение через сверку ledger, Risk Runtime, PaperBroker и виртуальный ledger.
- Paper Observer отдельно оценивает существующий виртуальный портфель и не создаёт торговые намерения.
- `python -m bot` пока остаётся безопасной стартовой заглушкой, а не единым runtime.

Зафиксирован архитектурный вывод: автоматической цепочки «сбор данных → evidence provider → стратегия → Paper Controller» пока нет. Следующий безопасный этап — отдельный opt-in read-only market-data soak harness, который не импортирует и не вызывает PaperExecutionController, PaperBroker, paper ledger или live-order клиенты. Сначала fixture-тесты и проверка отсутствия побочных эффектов; затем отдельное решение о внешнем soak. До отдельного одобрения не запускать collectors/soak на Railway и не включать Paper Observer.

### Выполненные действия
- Проверены исходники `collector.py`, `market_data_quality.py`, `paper_controller.py`, `paper_observer_scheduler.py`, `risk_runtime.py`, `__main__.py`, API endpoints и тесты evidence provider.
- Подтверждено, что report хранит привязанный объект `market_observation`; отдельный strategy loop пока отсутствует.
- CI #1112: SUCCESS, run ID `50395563120`.
- CI #1113: SUCCESS, run ID `50396222199`, HEAD `8ccb8c825ee9ac9872d042e5487c7241df62a47a`.
- Добавлен документ `docs/DEMO_RUNTIME_INTEGRATION_AUDIT_2026-12-19.md`; обновляются README и status audit.
- Внешний feed soak, Railway deployment changes и real-money execution не выполнялись.



## 2026-12-19 — Read-only market-data soak harness

### Пользователь
ок

### Ассистент
Продолжена разработка read-only DEMO интеграции. Сначала проверены существующие компоненты и подтверждено, что API уже предоставляет system status и BTCUSDT flow analytics, а `MarketDataEvidenceProvider` умеет получать оба ответа через внедрённые fetch-функции. Новый параллельный collector не создавался.

Добавлен `src/bot/market_data_soak.py`:
- Отдельный opt-in runner и CLI для двух существующих read-only endpoint.
- По умолчанию выключен; CLI требует `MARKET_DATA_SOAK_ENABLED=true` и явный `MARKET_DATA_API_BASE_URL`.
- Ограничены тайм-ауты каждого запроса, количество циклов и интервал; предусмотрена graceful cancellation.
- Каждый цикл классифицируется как `healthy`, `degraded` или `blocked`.
- В сводке — ограниченные reason codes, длительность и возраст четырёх источников: trades, trade heartbeat, order-book sample и order-book heartbeat. Полные payload и тексты исключений не сохраняются и не логируются.
- Модуль не импортирует PaperExecutionController, PaperBroker, paper ledger, Risk Runtime, strategy adapters, account clients или live-order interfaces. Он не создаёт risk events, strategy intents, fills или portfolio mutations.

Добавлено восемь fixture-тестов: здоровые данные, degraded/malformed payload, endpoint failure/timeout, отмена, лимиты, disabled-by-default и проверка отсутствия execution dependencies.

### Исправления по результатам CI
- CI #1115 выявил, что bounded summary мог обрезать код ошибки endpoint. Исправлен приоритет fetch-failure reason codes.
- CI #1116 (run ID `50399875876`) — SUCCESS.
- При добавлении source ages уточнён тест: возраст order-book sample берётся из timestamp, а не копируется из округлённого API поля.
- CI #1118 (run ID `50400511906`), commit `a0953563c57b1f9e264974385a7daa866c249869` — SUCCESS: 640 tests passed, Ruff, encrypted backup/restore, Compose validation, isolated DEMO smoke и full Docker smoke.

### Документация и ограничения
- Обновлены README, status audit и `docs/DEMO_RUNTIME_INTEGRATION_AUDIT_2026-12-19.md`.
- Добавлен `docs/READ_ONLY_MARKET_DATA_SOAK_RUNBOOK.md`.
- Внешний feed soak не запускался. Railway не изменялся; collector, soak harness и Paper Observer не запускались; paper fills и реальные сделки не создавались.
- Перед любым внешним soak необходимо отдельное явное одобрение. Интеграция стратегии с PaperExecutionController остаётся отдельным будущим этапом.


## 2026-12-19 — First private Railway endpoint probe

### Пользователь
делай

### Ассистент
Проверен существующий Railway API deployment без изменений конфигурации и без запуска collector:
- Private verifier `btc-readonly-api-soak` (`d1ea4843-3311-4863-b02b-f9cb9ad79185`) прошёл: четыре последовательных цикла, оба read-only endpoint `/v1/system/status` и `/v1/market/flow-analytics/BTCUSDT` вернули HTTP 200 и JSON.
- Отдельная проверка свежести `btc-feed-freshness-gate` (`ece48059-1f81-4634-a45f-d8a7324d6112`) не прошла: storage ready, `live_execution_enabled=false`, но BTC trades, heartbeat, orderbook sample и orderbook heartbeat имеют status `unknown`, ages null.
- Вывод: private API и БД доступны, но реальных актуальных BTC feed evidence в БД нет. Это не полный внешний soak и не запуск Python harness.
- API deployment остался на commit `8b6e3ac7`; публичный домен не создавался; Railway config не менялся; collectors, harness, Paper Observer и execution не запускались.

Следующий шаг требует отдельного явного одобрения на запуск существующих read-only Binance market-data collectors на Railway. После появления heartbeat и данных запустить ограниченный Python soak harness. Strategy, Paper execution и live trading не включать.


## 2026-12-19 — Approved bounded BTCUSDT Railway feed probe

### Пользователь
да,расходуй тестовые 5$,на твое усмотрение,если уже необходимо.

### Ассистент
Подтверждено разрешение использовать до $5 тестовых Railway credits. Перед запуском проверено, что общий collector запускает дополнительные источники, поэтому он не использовался. Добавлен отдельный opt-in worker с жёстким лимитом 900 секунд, который запускает только BTCUSDT aggregate trades и sequence-checked order book.

### Пользователь
на твое усмотрение,продумай и делай

### Ассистент — выполненные действия
- Добавлен `src/bot/btc_feed_probe.py`, тесты и runbook. Commit `385a3d47f552365e8030708ac8a89362809f4a4e`; CI #1121 SUCCESS.
- Временный Railway worker работал 15 минут (22:55:12–23:10:12 UTC), затем штатно отменил оба stream task и закрыл соединение с БД.
- Два 10-минутных verifier hold прошли: BTCUSDT aggregate-trade history оставалась contiguous; order-book endpoint продолжал возвращать свежий `sequence_synchronised` sample.
- Для проверки актуального API создана временная read-only копия с отключёнными Paper Observer, paper valuation и copy-trading loop. В существующем API и PostgreSQL конфигурация не менялась.
- Обнаружено и исправлено несоответствие поля order-book update ID: API теперь читает `OrderBookSample.last_update_id` из БД. Commit `b9a33c66c3dd67ad8f4f24e9a3205af7dc5bd9ed`; CI #1122 SUCCESS (644 tests, Ruff и workflow smoke/backup checks).
- Python soak harness выполнен после остановки collector: четыре цикла, 0 healthy, 4 degraded, 0 blocked. Причины включали отсутствие candle evidence, уже устаревшие после остановки heartbeat/sample и незавершённый order-book readiness gate. Этот результат не выдаётся за успешный full soak.
- Полный order-book readiness требует не менее 200 samples на интервале 2,700 секунд (45 минут). Candle collector не запускался, так как он не входил в согласованный 15-минутный scope. Эти ограничения не ослаблялись.
- Оба временных Railway сервиса удалены. В среде остались только исходные `api` и `Postgres`; staged changes отсутствуют. Реальные сделки, paper fills, strategy intents и portfolio mutations не создавались.
- Временные сервисы использовали около $0.0012; trial credit balance остался $5, current/projected bill — $0.

### Итог
Подтверждены 10-минутная непрерывность сохранённой истории сделок и свежесть последовательного снимка стакана. Полный MarketDataEvidenceProvider gate не пройден. Для корректного повторного Python soak нужно запускать harness одновременно с feed collectors, добавить отдельное разрешение на candle source и обеспечить 45-минутную историю стакана. Стратегии, Paper Observer и execution остаются отключёнными.


## 2026-12-19 — Corrected BTCUSDT read-only soak preparation

- Confirmed the history math: 2,700 seconds at 15-second cadence gives about 181 samples; a 3,600-second probe fills the API's 240-sample history cap and spans about 3,585 seconds.
- Kept the standard 15-second order-book sampling cadence; no collector cadence override is needed.
- Added a dedicated BTCUSDT 1-minute candle polling task, without enabling THORChain, news, stablecoins, other symbols, strategies, or execution.
- Raised the opt-in probe hard cap to 3,600 seconds (60 minutes) to fill the API's 240-sample history window. This is code preparation only.
- The full Python harness must run concurrently with the collectors. No longer Railway worker or API mirror has been started; the earlier approval covered only the 15-minute test.


## 2026-12-19 — Диагностика BTCUSDT после неуспешного 60-минутного теста

### Пользователь
делай

### Ассистент
Продолжена работа над read-only диагностикой после 60-минутного BTCUSDT feed probe. Сам тест и параллельный 10-cycle API soak завершились без прохождения quality gate: 0 healthy, 10 degraded, 0 blocked. Это не было исправлено простым ослаблением критериев; причина деградации пока не подтверждена.

В код добавлены lifecycle-логи для Binance Spot потоков:
- order book: попытка соединения и открытие WebSocket, первое depth-событие, REST snapshot update ID, успешный snapshot bridge, счётчики полученных/применённых событий и sample callbacks, последний update ID при завершении;
- aggregate trades: попытка соединения и открытие WebSocket, первое и далее каждое 1000-е событие, последний aggregate trade ID и чистое завершение потока;
- существующие supervisor traceback/error logs сохраняют сведения об исключениях и цепочках причин при ошибках соединения, проверки данных и записи.

Добавлены регрессионные тесты на новые диагностические сообщения. Порог свежести, правила последовательности, 15-секундный интервал семплирования и read-only границы не ослаблялись.

Проверки GitHub Actions:
- CI #1133, run ID 50423629572, code commit e191dc429ae78682d8590885c2709550f972f8ab: SUCCESS — 645 tests passed, Ruff и полный набор инфраструктурных проверок;
- CI #1135, run ID 50424319195: SUCCESS — 645 tests passed, Ruff, backup/restore, Compose validation и Docker/DEMO smoke checks;
- CI #1136, run ID 50424596678: SUCCESS — те же тесты, lint и инфраструктурные проверки после обновления runbook;
- CI #1137, run ID 50424857995: SUCCESS — те же проверки после обновления README.

Обновлены project status audit, DEMO integration audit, read-only market-data soak runbook и README. Изменения сохранены в рабочей ветке foundation/modular-bot. Временные Railway feed worker, API mirror и soak verifier были удалены; исходные API и PostgreSQL не менялись. Нового Railway запуска не делалось.

Следующий шаг — только после отдельного разрешения провести ограниченный read-only тест и проверить новые логи. Не запускать Paper Observer, стратегии, Risk Runtime, PaperExecutionController, paper execution или live trading. Этот этап не доказывает готовность системы к торговле или прибыльность.

## 2026-12-19 — Open-source charting terminals and market-statistics audit

По запросу пользователя выполнен дополнительный targeted source review публичных GitHub-проектов: TradingView Lightweight Charts, OpenAlgo Charts, OpenCharts, Order Flow Tracker, TradeX и OpenBB Platform. Проверялись не только README, но и выбранные исходники адаптеров, нормализации, агрегации, order-flow engine, feed logging, history/live интерфейсов и adapter conformance tests. Репозитории не клонировались и не запускались; нагрузочные/живые проверки этих проектов не проводились.

Основные выводы:
- Lightweight Charts — только renderer, не источник и не валидатор рыночных данных.
- OpenAlgo Charts отделяет chart engine от host data feed; полезны раздельные модули feed/model/indicators/profile/replay.
- OpenCharts даёт чёткий контракт history + pagination + live subscription + connection state и conformance tests на порядок свечей, timestamp units, pagination и unsubscribe. Его demo использует настоящую историю, но синтетические bid/ask/depth и replayed ticks — визуальную активность нельзя считать доказательством реального feed.
- Order Flow Tracker нормализует multi-venue trades/books, строит footprint по цене и времени, delta/imbalance, VWAP, realized volatility, volume z-score и агрегирует стаканы. Его Binance depth сочетает top-20 stream и отдельный REST snapshot для глубины; это не замена нашему строгому sequence-synchronized local book.
- TradeX имеет plugin contract для источников, REST polling fallback для candle-only feeds, а также feed logger с counters, last-data age, median/p95 lag, reconnects/errors и silent-stream alerts. Его order-flow API честно разделяет real aggressor delta и estimated candle-direction delta. AGPL-3.0: не копировать код без отдельного license review.
- OpenBB полезен как provider-extension pattern для стандартизации внешних источников, но не заменяет наши low-latency collectors и evidence gates.

Рекомендации записаны в отдельном audit документе: единая цепочка normalized events -> validation -> persistence -> analytics -> API/WebSocket -> renderer; отдельные freshness/coverage rules для trades, books, candles и derivatives; provenance и actual-vs-estimated маркировка каждой статистики; feed observability; history/live gap backfill; deterministic replay; adapter conformance tests.

Изменения только в документации: создан docs/OPEN_SOURCE_MARKET_TERMINALS_AUDIT_2026-12-19.md, добавлена ссылка в README и запись в этот transcript. Никакие сервисы, Railway config, runtime, collectors, стратегии, Paper Observer, Risk Runtime или execution paths не запускались и не менялись. Торговых операций не было.


## 2026-12-19 — Deep source-code review of open-source charting and market-data terminals

Пользователь попросил скачать исходники и подробно разобраться в реализации. Выполнена попытка `git clone --depth 1` OpenAlgo Charts в локальный контейнер, но DNS/network среды не разрешает `github.com`; архивы целиком локально скачать не удалось. Не выдаём это за успешное клонирование. В качестве альтернативы через GitHub source integration рекурсивно просмотрены деревья трёх репозиториев и извлечены для чтения полные выбранные исходные файлы и тесты.

Изучены OpenAlgo Charts (feed types, CandleBuilder, OpenAlgo WS/REST feed, request pool, DataLoadingController, timeframe feed/live, footprint classifier/aggregator, volume profile, indicators, tests), OpenCharts (adapter contract, conformance tests, Binance example adapter, demo feed, MarketDataBridge) и OrderCraft (Go L1/L2 interfaces, provider coordinator, cache, timeframe aggregation, Binance/DataBridge providers, DeltaAggregator, frontend candle merge and volume profile, tests/provider guide).

Существенные выводы:
- OpenAlgo: auth-ack gate, heartbeat watchdog, jittered reconnect, ref-counted subscriptions, shared/cancellable history requests, deadline, generation guard, stale/error states, paging and live/history reconciliation. CandleBuilder distinguishes LTQ vs cumulative day volume, marks partial bars provisional, reconciles history. Default late-tick policy can fold old ticks into active candle, which is not suitable for our strict evidence/continuity path.
- OpenAlgo footprint explicitly requires classified trade-by-trade bid/ask events. Tick-rule fallback is inference. OHLC volume profile is approximate. OI missing readings remain gaps, not zero.
- OpenCharts: backend-neutral contract with oldest-first history, from/to paging, live subscription and connection state; conformance checks timestamps, ordering, limits, paging and unsubscribe. Binance sample is top-of-book `@bookTicker`, not trade tape/depth. Demo replays real historical closes backwards at current timestamps and adds synthetic spread: visually live is not connected live evidence.
- OrderCraft: L1/L2 provider capability tiers, normalized tick/trade/depth models, explicit provider routing, LRU/TTL candle cache, SingleFlight, incremental Delta/CVD/footprint. Tick model includes TradeID but the inspected aggregator itself does not deduplicate it; upstream dedup must be verified. DataBridge is a separate service dependency. Its frontend OHLC volume profile is still an approximation.

Detailed findings, caveats, source revisions, implementation recommendations and non-actions are in docs/DEEP_SOURCE_CODE_REVIEW_2026-12-19.md. No external source was copied, no dependency added, no Railway/runtime change, no collectors or execution activated, no orders placed.


## 2026-12-19 — Aggregate-trade reconnect recovery and CI follow-up

Пользователь подтвердил продолжение работы после зелёного CI. Выполнена сверка документации с текущим кодом восстановления aggregate trades и последним CI.

- Механизм восстановления после WebSocket reconnect реализован: live события буферизуются, REST `/aggTrades` загружает пропущенные ID начиная со следующего после последнего сохранённого, страницы проверяются на строгую последовательность, overlap с буфером удаляется, live tail обязан продолжиться без разрыва.
- Ограничение — не более 20 страниц по 1,000 записей за reconnect. При превышении лимита или несовпадении ID восстановление завершается fail-closed, без молчаливого перескакивания.
- Heartbeat не становится healthy только от REST backfill: нужны минимум два принятых live WebSocket события на активном соединении и непрерывное rolling coverage. После обработанного disconnect отложенный flush не может вернуть healthy.
- CI #1159 (run ID 50484375596) и CI #1161 (run ID 50486295087, commit d7f47a41eb1bae0bcf31e21583da607ff9140a74) завершились SUCCESS. В #1161 прошли SQLite/PostgreSQL tests, Ruff, shell/portal syntax, encrypted backup/restore, Compose validation и DEMO/full Docker smoke tests.
- CI #1160 выявил устаревшую фиксированную дату в тестовой фикстуре BTC-свечи. Исправлена только фикстура — теперь timestamp динамический; production freshness thresholds не ослаблялись.
- Важное ограничение: backfill начинается от последнего сохранённого ID и не ищет старые внутренние пропуски ниже него. Реальное восстановление после биржевого разрыва WebSocket ещё не проверено; автоматические тесты подтверждают только кодовые сценарии.
- Нового Railway запуска, deployment или изменения конфигурации не было. Исходные API/PostgreSQL не менялись. Коллекторы, Paper Observer, стратегии, Risk Runtime, paper execution и live orders не запускались.

Следующий этап — подготовить отдельное ограниченное read-only испытание BTCUSDT с перекрытием активных источников и evidence harness. Запускать его можно только после отдельного явного разрешения; все торговые/execution paths остаются отключёнными.


## 2026-12-19 — Исправление конфликта REST/WebSocket и результат CI #1165

- В диагностическом Railway-запуске REST backfill успешно восстановил 23 aggregate-сделки, затем сборщик получил повтор той же сделки через WebSocket и завершился с `Aggregate trade ID replay has conflicting payload`.
- Причина: REST Binance не содержит event-time `E`; нормализатор подставляет trade time и ставит source `binance_spot_aggtrade_rest`. WebSocket присылает event time и source `binance_spot_aggtrade`. Старый хеш ошибочно считал эти транспортные метаданные частью экономической идентичности.
- Исправлено: хеш идентичности включает symbol, aggregate ID, price, quantity, quote quantity, trade time и aggressor side; source/event_time исключены. При совпадении WebSocket-копия обновляет REST source/event_time, но не создаёт вторую запись. Реальное расхождение экономических полей остаётся fail-closed.
- Добавлен тест: REST-first запись, повтор REST, повтор WebSocket с обновлением метаданных и отклонение изменённого quantity.
- CI #1165 (run ID `50493186250`, commit `4585a8f6b60b328c7d92c983a6b4ebe6284e3cde`) завершился SUCCESS: SQLite/PostgreSQL tests, Ruff, syntax checks, encrypted backup/restore, Compose, DEMO и full-stack smoke.
- Railway 60-минутный тест не пройден и не завершён: диагностический процесс остановился на найденном дефекте. Временный runner и тестовый PostgreSQL удалены; удаление отсоединённого временного volume было отправлено Railway и на последней проверке ещё применялось. Исходные API/PostgreSQL оставались Online и не изменялись. Торговые и execution-компоненты не запускались.
- Следующий шаг: проверить завершение удаления временного volume и чистоту временного проекта, затем повторить ограниченный read-only BTCUSDT soak. Успешный CI не заменяет реального длительного теста биржевых потоков.

## 2026-12-19 — Добавление THOR AI HUB как отдельного freemium-модуля

### Пользователь
пока идет тест,есть мысль прикрутить вдальнейшем к нашему порталу различных ai ассистентов(для помощи начинающим в крипте,консультаций клиентов итп),можем подключить и этот твой чат итп,подумай над этим,посмотри в сети как это делают в приложениях

да,все так,внеси это пока в проект как отдельный раздел/модуль,с бесплатно-платным доступом клиентов,прибыль лишней не бывает

### Ассистент
Зафиксировано направление THOR AI HUB — отдельный модуль портала с несколькими специализированными помощниками: Crypto Tutor, Market Analyst, Client Support, Portfolio & Risk Explainer и Technical Assistant. Модель монетизации — Free / Pro / Premium / VIP-Team: бесплатное обучение и базовая поддержка, платные уровни дают большие лимиты, расширенную аналитику, историю, отчёты и приоритетную поддержку.

Архитектурная граница: AI Gateway с адаптерами провайдеров моделей (первый кандидат — OpenAI API), маршрутизатором специалистов, permission-aware Knowledge Base и строго ограниченными read-only инструментами Portal Data API. Модели не получают прямого доступа к БД, чужим данным, ключам, кошелькам, ордерам или торговому исполнению. Права и лимиты проверяются сервером, usage/cost учитываются по пользователю, предусмотрены hard spend caps, аудит и человеческая эскалация.

Добавлен самостоятельный проектный документ docs/AI_HUB_ARCHITECTURE.md; мастер-план портала и коммерциализация дополнены описанием, README обновлён. Это пока архитектурный модуль: API интеграция, интерфейс, аккаунты, платежи и вызовы моделей не реализованы и не развёрнуты. Railway-тест и рабочие сервисы не менялись.


## 2026-12-19 — AIH-2 durable usage ledger and CI #1178

Продолжена реализация THOR AI HUB после AIH-1. Добавлены SQLAlchemy-модели ежедневных usage buckets и отдельных request reservations, миграция Alembic `0024_ai_hub_usage_ledger`, атомарное ограничение дневной квоты, уникальность request ID в рамках principal, idempotent token settlement и консервативная обработка failed/uncertain запросов (резерв квоты и ключ идемпотентности не возвращаются автоматически). Поддержаны PostgreSQL и SQLite; Alembic metadata включает новые модели.

Первый CI #1177 выявил только устаревшие hard-coded ожидания версии миграции в backup/restore и DEMO smoke checks (они ожидали 0023). Оба ожидания обновлены до 0024. CI #1178 (run ID `50500808373`, commit `da655e660ef027eea9ed234253c04673964d47bb`) завершился SUCCESS: SQLite/PostgreSQL tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke и full Compose build/smoke прошли.

Документация AI Hub и README синхронизированы с фактическим состоянием. Важно: ledger пока не подключён к customer-facing API или production service factory; customer authentication/tenant isolation, UI, provider adapter, payment/billing и Railway deployment отсутствуют. Используется только mock provider; внешних/платных AI вызовов нет. AI не имеет trade execution, wallet signing, withdrawal или secret access. Никакие Railway services, рабочие API/PostgreSQL, collectors, стратегии, Paper Observer, Risk Runtime или execution paths не запускались и не менялись.


## 2026-12-19 — Исправление оркестрации read-only BTC soak

В предыдущем Railway-тесте итоговый 10-цикловый soak был запущен после завершения двух 30-минутных процессов сборщиков. Поэтому проверки heartbeat/свежести в финальной части видели уже остановленные потоки; это дефект последовательности теста, а не доказательство неисправности самих потоков.

В `src/bot/btc_feed_probe.py` добавлен опциональный concurrent soak: он стартует отдельной asyncio-задачей внутри жизненного цикла BTCUSDT collectors (aggTrades, sequence-checked diff-depth, 1m candles). Нужны два явных opt-in флага, частный API URL и расписание, которое по расчёту укладывается минимум за 30 секунд до остановки сборщиков. По умолчанию функция выключена. Runbook обновлён: для следующего одобренного прогона использовать один непрерывный 60-минутный процесс и запуск soak после 51-й минуты, а не два последовательных 30-минутных процесса с проверкой после остановки.

Добавлены тесты concurrent orchestration и отказа при расписании, выходящем за окно сборщиков. Это подготовка кода и тестов, не новый Railway запуск. Новых расходов, деплоя и изменений рабочих сервисов нет. AI Hub остаётся на паузе. Следующий внешний тест требует отдельного явного одобрения пользователя.



## 2026-12-19 — AIH-2 fail-closed ledger consistency and CI #1194

Продолжена работа над THOR AI HUB после возобновления пользователем. Найдено расхождение: in-memory ledger при ошибке провайдера удалял reservation, тогда как durable PostgreSQL ledger сохранял failed/uncertain reservation и idempotency key. Это могло освобождать дневную квоту и допускать повторное использование request ID только в тестовой/локальной реализации.

Исправлено: in-memory ledger теперь сохраняет failed reservation как неопределённый результат; он учитывается в квоте, не может быть повторно использован и не может быть позднее ошибочно settled. Успешный одинаковый settlement остаётся идемпотентным. Добавлены regression tests для provider failure и нарушения provider response contract.

CI #1194 (run ID `50504504211`, commit `0c629a81d9b83965bdfc0da89ed1fa01a4d58523`) завершился SUCCESS. Все этапы прошли: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Docker Compose validation, isolated DEMO build/smoke и full Compose build/smoke.

Документация синхронизирована. Следующий безопасный этап — изучить существующие HTTP/provider patterns и подготовить OpenAI Responses API adapter с локальными mock HTTP tests. Реальных API-вызовов, платных расходов, API key/secrets, публичного подключения, customer billing или Railway изменений не делалось. Customer auth и tenant isolation остаются обязательными до public route. AIH не имеет торговых, wallet или execution capabilities.


## 2026-12-19 — AIH-3 OpenAI Responses adapter foundation

После успешного CI #1197 (run ID `50505093844`, commit `8e5d4a7f9b28b00aa75b0d8a7091cdea78eeb70f`) начата реализация отдельного provider adapter. Добавлен `src/bot/ai_hub_openai.py`, реализующий provider protocol через фиксированный официальный `https://api.openai.com/v1/responses`. Запрос передаёт инструкции конкретного ассистента, пользовательский input, модель и лимит output tokens из entitlement. Ответ проверяется по тексту и usage.

Защитные свойства: нельзя передать произвольный base URL; ключ не логируется и не попадает в ошибки; provider response body не раскрывается; нет автоматических повторов после HTTP error, timeout или transport failure, поскольку исход вызова/оплаты может быть неопределённым; пустой/невалидный ответ и превышение токен-лимита отклоняются. Добавлены mock HTTP tests через `httpx.MockTransport` для корректного запроса/ответа, usage, 429 без retry, timeout без retry, malformed/empty responses и валидации параметров.

Это только локально тестируемая основа: adapter не подключён к AIHubService factory, customer-facing API, порталу или Railway. Реальных OpenAI запросов, API key, платных расходов и production deployment нет. Код и тесты закоммичены; CI после этих новых изменений ещё должен завершиться успешно. Customer auth, tenant isolation, spend caps и операционный lifecycle остаются отдельными обязательными воротами.


## 2026-12-19 — AIH-3 adapter hardening and CI #1206

После предыдущего этапа добавлены жёсткие локальные пределы OpenAI Responses adapter: максимум 4,096 output tokens, 8,000 символов пользовательского сообщения и 12,000 символов инструкций ассистента. Timeout должен быть конечным положительным числом. Проверки oversized input, превышения output cap и некорректного timeout подтверждают отказ до HTTP-вызова. Автоматические повторы неоднозначных provider failures по-прежнему запрещены.

CI #1206 (run ID `50506394483`, commit `ed45f30daeed35987c44688b3b77c99055ff204d`) завершился SUCCESS. Все этапы прошли: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Docker Compose validation, isolated DEMO smoke и full Compose build/smoke.

Документация AI Hub синхронизирована отдельным commit `a9291d6303874317bdc2f7bc9f7c0c7c1666c9ba`. Это подтверждает автоматическую проверку репозитория, но не production readiness. Реальных OpenAI API calls, API key, платных расходов, customer-facing route, portal integration или Railway deployment нет. Следующий этап — спроектировать customer authentication, tenant isolation и серверное получение principal; до этого AI Hub нельзя открывать клиентам. Торговые и wallet/execution capabilities остаются запрещены.


## 2026-12-19 — AUTH-0: customer identity and tenant-isolation design

### Пользователь
ok

### Ассистент
Подтвердил продолжение после успешной синхронизации документации AI Hub. Проверил CI #1208: SUCCESS, все этапы workflow прошли.

Проверил текущую авторизацию портала: в `src/bot/api.py` существует административная Bearer-token dependency на `ADMIN_API_TOKEN`; клиентской регистрации/авторизации, внутренних пользовательских ID, tenant membership и tenant-scoped authorization пока нет. AI Hub принимает `principal_id` от вызывающего кода, но это не удостоверяет личность.

Создан документ `docs/AI_HUB_IDENTITY_AND_TENANCY_DESIGN.md`. Предложены managed OIDC identity provider (выбор поставщика отложен), внутренние UUID пользователей, tenants и memberships, серверное формирование principal context, разделение личных и tenant данных, раздельные лимиты пользователя и биллингового tenant, защита диалогов и usage ledger, privacy/retention и тесты cross-tenant isolation. Административный токен остаётся отдельным и не используется как клиентский login.

Документ добавлен в README, Portal Product Master Plan, AI Hub Architecture и Implementation Notes. Это проектирование, не реализация: код авторизации, миграции пользовательских таблиц, клиентские маршруты, провайдер идентификации и деплой не создавались. Следующий шаг — сверить схему с текущими storage/migration patterns и подготовить AUTH-1 сравнение OIDC-поставщиков с точки зрения GDPR/EU, MFA, восстановления аккаунта, экспорта/удаления, цены и зависимости от поставщика. Никаких платных услуг и production-изменений не запускалось.


## 2026-12-19 — AUTH-1: identity-provider comparison and CI #1215

Проверен результат CI #1214: SUCCESS, job завершился без ошибок. Затем создан `docs/AI_HUB_IDENTITY_PROVIDER_REVIEW.md` с сравнением WorkOS AuthKit, Supabase Auth, Auth0 и Clerk по опубликованным возможностям, стоимости, EU data processing и архитектурным ограничениям.

Предварительный кандидат для отдельной технической оценки — WorkOS AuthKit: опубликованная бесплатная квота и функции organizations/MFA/RBAC выглядят подходящими. Но провайдер НЕ выбран: до этого нужны письменные подтверждения по EU processing locations, DPA, subprocessors, международным передачам, retention/deletion и support access. Supabase требует учитывать цену Pro от $25/месяц, residency caveats и дополнительную платформу; Auth0 Essentials опубликован от $35/месяц; Clerk отложен из-за отсутствия выбора регионального размещения.

CI #1215 (run ID `50507608314`, commit `0c5102a9a4d497afad37ab50027816df3b2caaa6`) завершился SUCCESS. Это проверка репозитория, а не подтверждение соответствия провайдеров GDPR или production readiness. Обновлены README, AUTH-0 design, AI Hub implementation notes, architecture и portal master plan со ссылками на обзор.

Аккаунты провайдеров не создавались, клиентские данные не передавались, платные планы/услуги не подключались. Клиентская авторизация и tenant isolation ещё не реализованы. Railway, существующие сервисы и торговые/execution paths не менялись и не запускались.


## 2026-12-19 — AUTH-2 identity and tenant schema foundation

После CI #1221 SUCCESS продолжена работа над AUTH-2. В GitHub добавлены `src/bot/identity.py`, миграция `0025_portal_identity_tenants`, тесты `tests/test_identity.py`; Alembic настроен на импорт новых моделей. Схема включает внутренние UUID пользователей, уникальную внешнюю OIDC identity по паре issuer/subject, tenants и memberships с ограниченными ролями и статусами. `IdentityRepository` разрешает только активного пользователя с активным членством в выбранном активном tenant. Неизвестные identity и приостановленные user/tenant/membership отклоняются.

CI #1227 (run ID `50508583815`, commit `ec5afe0da5011cd114be80d794dcf530187d7c56`) завершился SUCCESS. Все 14 основных этапов прошли: SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/restore, Compose validation, isolated DEMO smoke и full Compose smoke.

Граница безопасности: это schema/repository foundation, а не готовая авторизация. OIDC JWT signature/issuer/audience/expiry/algorithm verification ещё не реализована; resolver должен получать issuer/subject только от будущего доверенного verifier. `VerifiedPrincipal` сам по себе не является доказательством аутентификации. Нет customer login/session, публичных customer routes, tenant-scoped resource API или AI Hub route. Административная Bearer-token auth не менялась. WorkOS не выбран, аккаунт не создан, платные сервисы и Railway не затрагивались. Следующий шаг — AUTH-3: реальная verifier boundary, tenant-scoped доступ к ресурсам, тесты подмены tenant/user в запросах и cross-tenant isolation; только после проверки можно рассматривать закрытый внутренний маршрут AI Hub.



## 2026-12-19 — AUTH-3: OIDC verifier and session foundation

По команде пользователя продолжил AUTH-3. Добавлены `src/bot/oidc.py` и `tests/test_oidc.py`: проверка JWT access token по фиксированным операторским настройкам issuer/audience/JWKS URL, подписи, разрешённого асимметричного алгоритма, обязательных claims `iss/sub/aud/iat/exp`, срока действия и not-before. JWKS загружается только по фиксированному HTTPS URL, redirects запрещены, размер ответа и token ограничены, ключи кешируются; неизвестный kid не вызывает повторную загрузку в пределах актуального кеша. Добавлен `PyJWT[crypto]` в API dependencies.

Добавлены `src/bot/sessions.py`, `tests/test_sessions.py` и миграция `0026_portal_sessions`: случайные opaque session/CSRF токены, в БД хранятся только SHA-256 hashes, срок сессии ограничен 5 минутами–24 часами, есть revoke, а при каждом resolve повторно проверяются active user, tenant и membership. CSRF hash сравнивается constant-time.

Граница: это только verifier/session foundation, не готовая авторизация. Нет выбранного OIDC-провайдера, discovery, Authorization Code + PKCE, nonce/login/logout flow, browser cookie middleware, CSRF/origin middleware, customer routes, tenant-scoped customer resources или AI Hub route. Существующий admin Bearer auth не менялся. Session repository должен вызываться только доверенным backend после успешной проверки токена и membership. CI для последнего набора изменений ожидает завершения. Railway, платные сервисы, production migration и клиентские данные не затрагивались.


## 2026-12-19 — AIH paused; priority returned to trading core

Пользователь распорядился поставить AIH на паузу, зафиксировать прогресс и продолжить основную работу. Зафиксировано: CI #1257 (run ID `50513258937`) завершился SUCCESS; тесты новой FastAPI session dependency и проверок cookie-session, Origin и CSRF прошли вместе с полным workflow. В AIH сохранены provider-neutral core, durable usage ledger, mock-tested OpenAI Responses adapter, identity/tenant schema, OIDC verifier, opaque sessions и session-security dependency. Это фундамент, а не готовая клиентская авторизация или production AI Hub: identity provider не выбран, login/logout и PKCE flow отсутствуют, dependency не подключена к публичным маршрутам, реальных/платных AI вызовов не было.

AIH и дальнейшая интеграция customer auth поставлены на паузу. Приоритет возвращён THORCHAIN BTC ACCUMULATOR: аудит существующих модулей, качество/восстановление рыночных данных, хранилище, аналитика, стратегии, независимый риск-менеджмент, терминал и длительные DEMO/Paper тесты. Никаких Railway действий, деплоев, новых расходов или торговых/execution запусков этим решением не разрешено.


## 2026-12-19 — BTC candle continuity quality gate

После фиксации паузы AIH основной фокус возвращён к рыночным данным THORCHAIN BTC ACCUMULATOR. При аудите обнаружено, что общий BTC quality gate проверял свежесть минутной свечи, но не включал полноценную проверку непрерывности истории. Исправлено: `/v1/system/status` теперь передаёт состояние последних пяти сохранённых 1m свечей; gate требует минимум две последовательные свечи, ноль пропусков/нарушений порядка и отсутствие будущих временных меток. Свежесть по-прежнему оценивается по времени открытия свечи. В soak отчёте возраст источников отделён от счётчиков диагностики.

CI #1267 (run ID `50515015637`, commit `4e206e705981c9f4a0472f8787d6c9d0e4820728`) завершился SUCCESS: 737 tests passed, Ruff и все workflow этапы успешны, включая SQLite/PostgreSQL, encrypted backup/restore, Compose и DEMO/full smoke.

Последний внешний Railway 60-минутный тест по-прежнему классифицируется как частично/неуспешный по quality gate: 0 healthy / 10 degraded, точная причина не установлена. Исправленная конкурентная оркестрация soak и расширенные логи пока не прошли повторную Railway-проверку. Временные runner/API mirror/test PostgreSQL/volume удалены; основные API/PostgreSQL не менялись. Новых Railway действий и запусков торговых компонентов не было. AIH остаётся на паузе.


## 2026-12-19 — Read-only audit of historical aggregate-trade ID gaps

В продолжение работы над надёжностью данных добавлен `src/bot/aggregate_trade_audit.py` и bounded keyset ID queries в `MarketStore`. Аудит проходит от минимального до максимального сохранённого aggregate_trade_id, вычисляет пропущенные диапазоны и количество недостающих ID. По умолчанию ограничен 20 страницами по 5,000 ID. Неполное сканирование возвращает `truncated`, а несогласованные результаты — `inconsistent`; неполный результат не объявляется полным. Функция только читает ID, не загружает payload сделок и ничего не исправляет. Не подключена к API, не запланирована и не запускалась на Railway production.

CI #1271 (run ID `50515848673`, commit `0fc6dac03eb6d8f7b5e3230f62ea653531d6e028`) завершился SUCCESS: 748 tests passed, Ruff и все workflow этапы успешны.


## 2026-12-19 — Historical audit cursor edge case

Дополнительно закрыт крайний случай, когда минимальный сохранённый aggregate_trade_id равен нулю: первая страница запрашивается без отрицательного after_id. CI #1273 (run ID `50516463704`, commit `5e87da1d4f51ff400c8068189bc19268c9033470`) завершился SUCCESS: 749 tests passed, Ruff и все остальные CI этапы успешны.


## 2026-12-19 — Local read-only operator CLI for historical ID audit

Создан `scripts/audit_aggregate_trade_history.py` и `docs/AGGREGATE_TRADE_AUDIT_RUNBOOK.md`. CLI принимает только уже существующий локальный SQLite-файл и открывает его через SQLite URI `mode=ro`. Он не создаёт БД/схему, не меняет записи, не запускает восстановление и намеренно не принимает PostgreSQL/Railway URL. Выводит JSON и разные exit codes для полной локальной непрерывности, найденных пропусков, неполного сканирования и ошибок. Проверены сценарии: непрерывные ID, точные пропуски, отказ создавать отсутствующую БД, отсутствие изменений данных. Тесты выполнялись только на изолированных временных SQLite-БД; Railway/production не затрагивались.

CI #1275 (run ID `50520167974`, commit `5d0b9194f90f6ef0da5461b24bda6cfc5d88505f`) завершился SUCCESS: 753 tests passed, Ruff и все workflow/DEMO/Compose smoke этапы прошли.


## 2026-12-19 — Bounded recovery of a detected aggregate-trade gap

Добавлен сервис `src/bot/aggregate_trade_recovery.py` и CLI `scripts/recover_aggregate_trade_gap.py`. Он восстанавливает только явно указанный диапазон ID (до 20,000 ID) через публичный Binance REST, страницы не более 1,000 записей. Весь диапазон сначала загружается и проверяется на точную последовательность и корректность, и только после этого может быть сохранён. По умолчанию dry-run; запись в локальную SQLite разрешается только с явным `--apply`. Частичные страницы, несовпадения, некорректные данные или уже существующие ID блокируют запись. Railway/production не поддерживаются и не затрагивались. После применения нужно повторно выполнить read-only audit.

CI #1278 (run ID `50521022413`, commit `c7ba6ad5f4b759910ec4df931dd20166ada0e857`) завершился SUCCESS: 759 tests passed, Ruff и все workflow/DEMO/Compose smoke этапы успешны.



## 2026-12-19 — Aggregate-trade audit page integrity and safe operator procedure

После успешного CI #1279 (762 tests) добавлены тесты, что пустая/исчезнувшая страница, повторяющиеся или неупорядоченные ID дают статус `inconsistent`, а не ложный `complete`. Коммит `375056751783bc180db106b980481b577f7b8bdd`, CI #50525354949: **764 tests passed**, Ruff и все остальные CI этапы успешны.

При повторном просмотре кода обнаружено важное ограничение: границы min/max и страницы ID сейчас читаются отдельными storage sessions, а не в рамках одного repeatable-read snapshot. Поэтому инструкция аудита усилена: до запуска необходимо остановить абсолютно все процессы, которые пишут в `aggregate_trade_records` для выбранного символа — live collectors, REST recovery, backfills и maintenance — и не запускать их до завершения сканирования. SQLite `mode=ro` защищает от записи самим CLI, но не блокирует параллельного писателя.

Следующий инженерный этап — спроектировать и покрыть тестами единый транзакционный snapshot scan с явными гарантиями для SQLite/PostgreSQL. До этого аудит нельзя считать согласованным снимком при работающих писателях. Railway/production не затрагивались, AIH остаётся на паузе.


## 2026-12-19 — Single-snapshot aggregate-trade audit and CI #1291

После CI #1290 (764 passed, 1 failed) по логам обнаружена ошибка размещения: `aggregate_trade_id_snapshot()` оказался внутри `AggregateTradeIdSnapshot`, а должен быть методом `MarketStore`. Исправлено коммитом `188138774cfad73a191db10c8be9fde1b6e47838`.

Теперь весь аудит использует один connection/transaction snapshot: SQLite начинает явную read-транзакцию до первого SELECT (включая WAL), PostgreSQL — `REPEATABLE READ` + `READ ONLY`. Добавлен тест конкурентного удаления ID в SQLite WAL: аудит продолжает видеть исходный ID в том же снимке, новая транзакция уже видит удаление. CI #1291, run ID `50531297696`, завершился SUCCESS: SQLite/PostgreSQL tests, Ruff, shell/JS syntax, encrypted backup/restore, Compose validation и DEMO/full Compose smoke прошли.

Операторский audit CLI остаётся локальным SQLite-only и read-only. Гарантия snapshot относится к сканированию; recovery/apply по-прежнему требует остановки writers на время repair. Аудит ограничен сохранённым min-to-max ID диапазоном и не доказывает полноту всей истории биржи. Railway и production не затрагивались. AI Hub остаётся на паузе.


## 2026-12-19 — Aggregate-trade audit page-size contract

During the post-snapshot audit review, identified that the algorithm assumed every storage adapter returned no more than the requested `page_size`. The scanner now checks page length before consuming any ID and returns `inconsistent` if the adapter violates that contract. This preserves the configured page/work bound and avoids accepting malformed adapter output as a valid scan. Added a regression test asserting the oversized page is rejected before any IDs are counted. The change is confined to code/tests/docs; no Railway/production access, recovery, live feed, or trading runtime was used.


## 2026-12-19 — Aggregate-trade audit CLI safe error reporting — CI #1298

Провёл финальную проверку операторского CLI и его тестов. Исправлено раскрытие локальных путей и низкоуровневых деталей ошибок: ошибки файловой системы, некорректного пути/ввода и неподдерживаемого режима теперь возвращают безопасные JSON-сообщения; неожиданные ошибки базы/драйвера выводятся обобщённо. Добавлены тесты для каталога вместо файла БД и повреждённой SQLite-базы.

CI #1298 (run ID `50533972462`, commit `a200e7d406c03270d99ed85d2c5bf36fa581d4f8`) завершился SUCCESS. Операторский инструмент по-прежнему работает только с существующей локальной SQLite в read-only режиме, не подключён к API и не поддерживает Railway/PostgreSQL. Никакие production-данные, Railway-сервисы, recovery/apply и торговые компоненты не запускались. AI Hub остаётся на паузе.


## 2026-12-19 — Order-book quiet-period sampling — CI #1305

Проверка рыночных данных выявила излишне жёсткую связь: отсутствие depth-событий дольше лимита свежести автоматически считалось устареванием потока, хотя WebSocket мог оставаться подключённым, а синхронизированный стакан — не меняться. Разделил свежесть событий и транспортную тишину: снимки неизменившегося стакана продолжают записываться с заданным интервалом, а переподключение выполняется по отдельному более длинному idle timeout. Добавлены регрессионные тесты на тихий период после корректной синхронизации со snapshot и на некорректную конфигурацию тайм-аутов.

CI #1305 (run ID `50535608265`, commit `07cd9a634cd80c3b56d4593e508104bfa7239da5`) завершился SUCCESS. Изменение проверено только CI; Railway, production и торговые механизмы не запускались. AI Hub остаётся на паузе.


## 2026-12-19 — Bounded one-minute candle gap recovery — CI #1312

После успешного CI #1306 продолжил аудит свечей. Добавлена адресная попытка восстановления пропущенных минутных свечей: сборщик ищет пропуски на границе с последней сохранённой свечой и внутри новой выборки, объединяет соседние интервалы и запрашивает у Binance только точные временные диапазоны. За один проход разрешено восстановить не более пяти пропущенных свечей. Ответ принимается только при точном совпадении количества, упорядоченных open timestamps, symbol и interval. Неполный, некорректный или выходящий за диапазон ответ не считается восстановлением: источник остаётся `degraded`, ошибка фиксируется. Исходные корректные свечи при этом могут быть сохранены, но качество не объявляется полным.

Добавлены тесты с mock Binance: восстановление пропуска на границе persisted history, точные временные границы запроса, неполный ответ источника и fail-closed поведение для упрощённых тестовых адаптеров. По пути исправлены найденные CI-несовместимости; промежуточные CI #1307–#1311 были отменены или завершились неуспешно, итоговый коммит проверен CI #1312 (run ID `50537580342`, SHA `121295ee36576ccaecf9832a8a8fecd159d01d6b`) — SUCCESS. Все этапы прошли, включая SQLite/PostgreSQL tests, lint, encrypted backup/restore, Compose и DEMO/full smoke.

Граница проверки: только GitHub и CI, mock-ответы Binance и изолированные тестовые БД. Реальный Binance soak, Railway/production, deployment, live/paper execution и торговые механизмы не запускались. AI Hub остаётся на паузе. Следующий шаг — документировать результат и продолжить аудит крайних случаев свечей и согласованности метрик сделок/свечей/стакана.


## 2026-12-19 — Empty candle response must fail closed — CI #1315

Следующий крайний случай в аудите свечей: пустой ответ Binance мог пройти анализатор непрерывности как `contiguous` и получить статус `ok`. Теперь сборщик отклоняет пустую выборку до проверки истории и записи, выставляя источнику статус `error`. Добавлен регрессионный тест: ноль сохранённых свечей и отсутствие здорового статуса.

CI #1315 (run ID `50538803071`, SHA `ba7cd993142c2ced19a5ac2c48d4ecf2f35205b5`) завершился SUCCESS. Проверка выполнена на mock-провайдере и тестовом хранилище; реальный Binance, Railway/production, collector runtime и торговые механизмы не запускались. AI Hub остаётся на паузе.



## 2026-12-20 — Order-book duplicate-message sampling starvation fixed — CI #1336

During CI hang isolation, two individual WebSocket tests timed out. The root cause was identified in the stream loop: an already-applied duplicate sequence message triggered `continue`, skipping the periodic sampling check. Repeated duplicate messages could therefore starve scheduled order-book samples. Fixed in commit `7f5c0b415caaa8710b2f7741ab0a47a1b03ee88b`: duplicates remain ignored, but the sampling schedule is evaluated on every loop iteration. Transport liveness is refreshed on valid received depth messages, including duplicates; event freshness remains strict for new sequence updates.

Full CI #1336 (run ID `50551413233`) completed SUCCESS. SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke and full Compose smoke all passed. Validation was limited to GitHub CI and isolated test infrastructure. No live Binance feed, Railway/production service or database, deployment, collector runtime, paper execution or trading path was used. AI Hub remains paused.


## 2026-12-20 — Проверка времени последней сделки и минутной свечи — CI SUCCESS

В продолжение read-only аудита добавлена проверка согласованности временных меток: последняя aggregate trade не должна опережать время последней наблюдённой/закрытой минутной свечи более чем на 1 секунду. При превышении порога quality gate возвращает unhealthy с причиной `bitcoin_candle_lags_latest_trade`. Отсутствующая или некорректная временная метка свечи также блокирует healthy-результат (`bitcoin_candle_close_timestamp_missing_or_invalid`). Добавлен разбор timezone-aware timestamps с нормализацией в UTC и регрессионные тесты на отставание свечи и отсутствие метки. В тестовой фикстуре soak добавлена корректная временная метка — защитное правило не ослаблялось.

Повторный CI run `50553838251`, commit `f76ea6206b122c4a4a7e25d28decb24fca515d92`, завершился SUCCESS. Прошли SQLite/PostgreSQL tests, lint, shell/portal syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke и full Compose smoke. Проверка ограничена GitHub CI и изолированной тестовой инфраструктурой: реальные потоки Binance, Railway/production, deployment, collector runtime, paper execution и торговые механизмы не запускались. AI Hub остаётся на паузе.

Следующий этап — продолжить аудит непрерывности ID aggregate trades, дубликатов и согласованности идентификаторов/времени между потоками. Полная синхронизация реальных рыночных потоков пока не подтверждена.


## 2026-12-20 — Cloudflare R2 off-site backup

По просьбе пользователя подготовлена независимая ежедневная копия исходников вне GitHub. Выбран частный Cloudflare R2 bucket `thorchain-project-backups` и Cloudflare Worker Cron Trigger (03:05 UTC), который независимо от GitHub Actions получает точный commit SHA ветки `foundation/modular-bot`, сохраняет dated source archive, SHA-256 и manifest. Worker также копирует объект `project/private-secrets.age` в ежедневную точку восстановления только как age ciphertext. Снимок исходников не включает Git history; для полной истории подготовлен отдельный ручной GitHub Actions workflow с git bundle, age encryption и проверкой удалённой копии.

Для конфигурационных паролей/токенов предусмотрен зашифрованный архив: ciphertext можно хранить в GitHub Actions secret `PRIVATE_SECRETS_ARCHIVE_B64` и в R2; Worker ежедневно копирует его в dated backup. Age private identity остаётся офлайн в двух защищённых местах. Никаких plaintext паролей, ключей, seed-фраз и wallet keystore в репозиторий или чат помещать нельзя. Wallet signing material остаётся офлайн.

Worker и конфигурация прошли локальные mocked smoke checks. CI run 50557064020 для коммита 35fadc9584b8a110634b40114990ffd3973dea54 — SUCCESS: 777 тестов, lint, encrypted backup/isolated restore, Compose и оба smoke-теста прошли.

Важно: Cloudflare bucket ещё не создан/подключён, Worker не развёрнут, GitHub Actions secrets и зашифрованный архив ещё не настроены, реальной загрузки в R2 и restore drill ещё не было. Поэтому off-site backup пока не считается активным. Railway, production и торговые механизмы не затрагивались; AI Hub остаётся на паузе.



## 2026-12-20 — Market-data lineage, research ledger and CI recovery

Continued work on the read-only market-data foundation. Commit `18c41ed274fe65c093770217eff68c876c81abbf` added a provenance-aware independent-source quorum contract and tests. The quorum tracks upstream lineage and excludes stale/future observations and overlapping aggregator inputs from independent votes. Five direct venue adapters (Binance, Coinbase, Kraken, OKX, Bybit) remain an architecture target only; the runtime and BTC quality gate are still Binance-specific.

Commits `dabfc9bc1493a488f48fae1886dcd11d48488941` and `8665fbaa3f84a99de6f9883d536754a4bcc0c51c` added/fixed the append-only market research evidence storage foundation: source registry with lineage/licence/methodology, raw spot observation records with event/receive/persist times and payload hashes, anomaly events with separate append-only reviews, and versioned research claims with counterarguments. Migration `0027_market_research_evidence` and SQLite/PostgreSQL tests were added. This remains schema/API groundwork; no live historical or market observations have been collected.

CI recovery: an earlier CI attempt exposed a syntax error in the new storage module, which was corrected. The next run exposed a restore-check expectation still pinned to migration `0026`; commit `a0e4c480d9a46d5f2b93b74ed9e3888ef2a2d842` updated the CI restore checks for migration `0027`. CI #1366, run ID `50635057957`, completed SUCCESS. Verified successful steps: SQLite/PostgreSQL tests, lint, shell and portal JS syntax, encrypted backup plus isolated restore, Compose validation, isolated DEMO build/smoke and full Compose build/smoke.

The successful CI result is a test-pipeline result only. It does not mean a production backup destination is configured or a real data collector is running. No Railway/production deployment, live feed collector, Paper Observer, strategy, risk runtime or real trade execution was started. AI Hub remains paused. Capital-preservation-first, spot-only, no leverage and no automatic real execution remain unchanged.

Next development focus: continue auditing the evidence-storage schema and design source request/collection attempt journaling and measurable per-source quality statistics offline, before requesting any permission to start collection. Preserve raw provenance, append-only corrections, independent-source lineage and fail-closed handling of conflicting data.


## 2026-12-21–22 — OIDC security foundation, thin Android client and daily context recovery

### Conversation decisions and work context

The user reaffirmed that the project must prioritize capital preservation, data integrity, reproducibility and security over speed or short-term profit. The application remains read-only / Paper Trading: no live order execution, no transaction signing or broadcasting, and no trading secrets in the client.

The security work advanced through the trusted identity and administrative-access foundation:
- role registry and authorization primitives remain storage/application building blocks, not a complete authentication boundary;
- exact external identity resolution uses the trusted `issuer + subject` pair;
- server-side administrative session storage, CSRF verification and session revocation primitives exist;
- OIDC login transaction storage uses hashed state/nonce/browser binding, encrypted PKCE verifier, bounded lifetime and atomic one-time consumption;
- migration 0043 adds OIDC encryption-key versioning; bounded cleanup exists as a callable repository operation, but no scheduler is deployed;
- strict ID-token validation and bounded JWKS parsing/URI validation have tests;
- JWKS network transport is still a design only. Do not treat the injected fetcher boundary as production-safe, and do not mount admin routes before the trusted OIDC callback, cookie/CSRF/origin/rate-limit and assurance-policy chain is complete.

Security hardening and verification:
- CI #2048 (run 51080491472), exact HEAD `4cc3e98dacd21232ff66c82bcc4d492bd996e5d0`: SUCCESS; 1214 tests and full workflow checks.
- CI #2056 (run 51086648036), exact HEAD `524539c54fd88b84ba14d9045711cfa81d192599`: SUCCESS.
- CI #2058 (run 51087919254), exact HEAD `79d25a2c4bdbc8a5c8f7f64e4cfe3551507caea9`: SUCCESS.
- Secure JWKS transport design: `docs/BTC_OIDC_JWKS_TRANSPORT_SECURITY_DESIGN.md`, commit `0eda905b3cbd4e1a4949bbe3f638e84ef8aaa022`.
- Trusted OIDC adapter spec updated to reference the transport design: commit `4e0d71945c2e55ce84860e7808921654ff94f651`.

At the last recorded check, CI #2063 (run ID `51090254081`, exact HEAD `4e0d71945c2e55ce84860e7808921654ff94f651`) was still `in_progress`; no success or failure had yet been confirmed. Next step is to poll that exact run and inspect jobs/results before proceeding. URL: https://github.com/russer111/test-connection/actions/runs/51090254081

### Mandatory thin-client architecture decision (2026-12-22)

The user proposed distributing only a free, minimal Android APK with limited client-side functionality, while keeping analytics, intelligence and sensitive components on owner-controlled server infrastructure. This is now a binding architecture requirement:
- APK is a thin client; it has no direct database access, trading/administrative secrets, strategy logic or trusted authorization decisions.
- All core analytics, strategies, risk engine, market/news data, databases, Paper Trading, journals and administration stay server-side.
- The APK communicates only with a public API boundary; server-side authorization and entitlement checks are authoritative.
- APK hardening (release signing, integrity checks, obfuscation) is defense-in-depth, not a promise that reverse engineering or modification is impossible.
- A compromised client must not expose the core, secrets, database or elevated privileges.

Specification: `docs/ANDROID_THIN_CLIENT_SERVER_SECURITY_ARCHITECTURE.md`; commits `7676078` and `6c41cfb` (as recorded in project context).

### Paused work and non-negotiable restrictions

- AIH remains paused; do not resume without explicit user permission.
- Transaction Security Guard / PR #32 remains paused; preserve its branch and PR, do not resume or merge without explicit permission.
- DEX Scalping Lab remains deferred.
- Railway must not be used and no funds may be spent without fresh explicit permission.
- PR #34 remains Draft and must not be merged without explicit user permission. Its unusually large diff/history must be reviewed separately; do not rewrite history or force-push.
- Preserve canonical GitHub work and independent backup requirements. Do not claim a backup is active unless an actual successful run and destination are verified.
- Keep production execution disabled; no wallet signing keys, transaction broadcast or automatic real trades.

### New standing workflow rule — daily chronology review

The user explicitly requested: at the beginning of each new project-work day, review the available chat chronology for the preceding 2–3 days, reconcile decisions, constraints, implementation/test status and open work with the repository, and resume only from the last verified point. This is a start-of-day action when the user returns; it is not a background process and must not be represented as one.

User message: “зафиксируй себе правило каждый новый день делать такие проходы по хронологии чата за два-три дня,для тебя будет полезно,чтобы ты чего то не упускал и не терял контекст”.

Assistant confirmed the daily review rule and clarified that it can only be performed when a conversation/work session starts, not autonomously in the background.

User then requested: “ок,и обнови текстовый файл беседы”. This entry records that update request and the corresponding archive maintenance.

### Immediate next action

Poll CI #2063 and confirm its terminal status. If successful, record the exact tested HEAD and workflow evidence; if failed, inspect logs and fix the concrete failure. Then continue the secure JWKS transport implementation/design verification without enabling admin routes prematurely. Keep the thin Android client/server separation as a mandatory design constraint.


## 2026-12-22 — JWKS HTTPS transport implementation started

The user asked to continue project work. First, CI #2063 was rechecked and confirmed **SUCCESS** on exact PR head `4e0d71945c2e55ce84860e7808921654ff94f651`; its SQLite/PostgreSQL tests, Ruff, shell/portal syntax, encrypted backup/isolated restore, Compose validation and DEMO/full-stack smoke steps all passed.

Implementation then began on the previously documented secure JWKS network boundary:
- Added `src/bot/btc_security_jwks_transport.py` with an aiohttp-based transport accepting only the exact configured JWKS URI.
- Added a custom DNS resolver that validates every returned address and passes numeric validated addresses directly to the connector, avoiding a separate DNS preflight followed by a second resolution.
- The resolver rejects empty/oversized answers, mixed public/private sets, loopback/private/link-local/multicast/reserved/unspecified addresses, IPv4-mapped IPv6, scoped IPv6, unsupported families/protocols, and special-purpose ranges that can appear globally routable according to a simplistic `is_global` check.
- The connector disables DNS cache and connection reuse; TLS certificate verification remains enabled and the URL retains the configured hostname for Host/SNI/certificate verification.
- Session disables environment proxies, cookies and decompression; requests disable redirects and explicit proxies; finite bounded timeouts are required; response status, content type, content encoding, framing headers, declared length and streamed byte count are checked before returning bytes.
- Added `aiohttp>=3.12,<4` to API optional dependencies.
- Added `tests/test_btc_security_jwks_transport.py` for resolver policy, destination binding, request settings, response framing, size bounds and timeout validation.
- CI workflow push trigger now includes `feature/**` so feature-branch changes are directly validated rather than relying only on PR synchronization.

Commits on `feature/btc-paper-valuation-history`:
- `9ab0efeb034e5756b93c21d79ea1cde705d9b0b3` — initial transport.
- `30a302f49b053dba5a884ff1f08569876b2c6a12` — initial tests.
- `a578c83e53b45a6d1a3af1caaa3b973e8bd7ff9e` — aiohttp optional dependency.
- `9138b34e48de95399cb88364340cf681949d91e9` — feature push CI trigger.
- `9c9fadec3fe9ff51f78fd36ebeed3cabaf7e08d4` — stricter DNS and HTTP framing checks.
- `62417e91e566202132685552c69f913c09f4a0fa` — added DNS/framing tests.
- `dc92da472a82e9c5e613deee91da0ad3ff665588` — special-purpose IP range rejection.
- `2193b99748c3aece7e84a547b907cc62f89ed20c` — tests for special-purpose ranges.
- `5636aa3488680c6ea852951af471c76b4fe33ef7` — reject non-finite/unbounded timeouts.
- `c462075c48eb3bd0230f6a048ab74690f74f8ed5` — timeout tests.

Verification status at archive time:
- CI #2072, run ID `51094047352`, exact HEAD `c462075c48eb3bd0230f6a048ab74690f74f8ed5`, was `in_progress`; container initialization was still running and code tests had not yet started. Do not claim this implementation passed CI until the exact run reaches a terminal successful state.
- Earlier runs #2066–#2071 were cancelled because subsequent commits superseded them; they are not test failures and provide no validation of the final code head.
- The current tests use deterministic resolver/session doubles. A deterministic local HTTPS integration test covering actual TLS hostname verification, SNI, connection pinning, redirect behavior and streaming limits remains a required next validation step before calling the transport security-reviewed or production-ready.
- The transport is not yet wired into the OIDC cache/provider adapter or any login/admin route. No production provider configuration, network egress, live authentication, deployment or trading capability was enabled.

Next step: monitor CI #2072 for exact HEAD `c462075c48eb3bd0230f6a048ab74690f74f8ed5`; inspect logs and fix any failures. Then add local HTTPS integration coverage and review the exact aiohttp version/API behavior before integrating the transport with the JWKS cache.



## 2026-12-24 — daily chronology review, multi-venue market data and first live public-feed soak

The user asked to review the full chronology for 2026-12-24 so no work or decision would be missed, establish the exact project stage, and proceed with the review. The review reconciled prior conversation context with GitHub branches, commits, pull requests, CI logs, the actual public-feed soak artifact, Railway state and backup workflows.

### Architecture decisions reaffirmed

- DEX is the opportunity-discovery and execution path.
- CEX venues (Binance, Coinbase, Kraken, OKX, Bybit) are market-data and analytics sources only; do not turn CEX data-source integration into CEX trading.
- THORChain BTC Accumulator remains a distinct module inside the wider multi-asset platform.
- Real transaction execution, signing and broadcasting remain disabled.
- AIH and AI Model Intelligence/Orchestration remain paused.

### Chronology and verified CI

- Night stage: CI #2499 SUCCESS for Bybit work. The separate branch `feature/multi-venue-market-data-failover` added opt-in Bybit collection, per-pair health, reconnect/snapshot and order-book/trade evidence.
- CI #2577 SUCCESS; CI #2579 SUCCESS with stricter OKX sequence/action checks.
- CI #2582 FAILURE: 1,672 passed, 7 failed because evidence contract versions were inconsistent (adapter/API v2 versus storage v1 and incomplete legacy fixture); alignment fixes followed.
- Coinbase test cycle found a missing `base_asset/quote_asset` propagation (`NameError`); commit `9122aa2` fixed it.
- The latest confirmed full CI on `feature/multi-venue-market-data-failover` is #2675, commit `4826d9de1d051f95bc999e1484b7ef86680267a3`: **1,742 passed, 2 warnings**, all workflow stages succeeded (SQLite/PostgreSQL, lint, shell/JS, encrypted backup/isolated restore, Compose, DEMO and full-stack smoke). This branch is not merged into `foundation/modular-bot`.

### First successful live public-feed soak

Branch `feature/public-feed-soak-runner`, commit `6c59b4f7c2d090e227414874331458b4de6980f8`:
- CI #2726 initially failed due to a missing `asyncio` import; commit fixed it and CI #2727 succeeded.
- Public Feed Soak workflow run #29 (ID `51637677458`) succeeded.
- A 4-minute preflight passed, followed by a separate 15-minute soak, both on isolated disposable SQLite databases. The runner does not read the production `DATABASE_URL`, start the application/API, activate failover or execute trades.
- Scope: BTC:USD only, top-10 L2 depth, Coinbase Exchange and Kraken Spot v2.
- Final 15-minute SQLite evidence: Coinbase 14,853 L2 rows and 32,454 trades; Kraken 137,565 L2 rows and 3,275 trades; 901 Coinbase heartbeat checkpoints.
- All checkpoint records were marked confirmed; the final Coinbase cursor matched the latest persisted trade ID. Both service heartbeats ended healthy with no last error.
- No duplicate L2 evidence hashes or trade IDs were found. L2 evidence-chain links were complete (14,852 Coinbase links and 137,564 Kraken links, zero mismatches); event/receive ordering was monotonic.
- The isolated DB contained zero Paper Trading runs and no application portfolio activity. This is a market-data ingestion soak, not a Paper Trading or strategy test.
- The 15-minute SQLite DB reached 277,147,648 bytes (about 264 MiB); compressed GitHub artifact size was 51,761,312 bytes. Storage growth is material and must be addressed before long-duration runs.
- The 4-minute preflight persisted Coinbase 4,015 L2 / 5,424 trades and Kraken 20,712 L2 / 483 trades, plus 242 checkpoints.
- GitHub artifact expires 2026-12-26 18:08:18 UTC. It was downloaded and inspected during the review; this is not proof of a separate permanent backup.

### Compact L2 draft and latest failed CI

Branch `design/compact-l2-evidence-storage`, PR #36, head `12b2f290bdd4`, base `feature/public-feed-soak-runner`, remains Draft/open and unmerged.
- It prototypes a versioned compact L2 event codec/replay, preserves exact decimal strings and checks Kraken v2 CRC32. PR safety scope explicitly excludes production DB writes, failover activation, Railway changes and trading.
- Earlier CI #2780 succeeded. CI #2790 and latest #2791 failed with 1,791 passed / 1 failed / 2 warnings.
- The one failing test is `test_kraken_native_snapshot_rejects_malformed_level_instead_of_dropping_it`: its malformed fixture uses `quantity` instead of Kraken v2 `qty`. The adapter correctly rejects it immediately with `KrakenProtocolError`, while the test incorrectly expects a later `VenueL2ReplayError` from the compact-event bridge. Correct the test to assert the adapter-level rejection; do not weaken strict input validation.
- CI #2791 is on the isolated PR #36 experiment branch, not on canonical `foundation/modular-bot` and not the successful public-feed soak run.

### Repository branch and PR state

- Canonical `foundation/modular-bot` was at `759abf4992de35aa10ef935aba92b1c3cbc547ef` before the documentation updates in this chronology review. Today's multi-venue, public-feed and compact-L2 code is still on separate branches and not merged.
- `feature/multi-venue-market-data-failover`: head `4826d9de1d05...`, CI #2675 SUCCESS, not merged.
- `feature/public-feed-soak-runner`: head `6c59b4f7c2d0...`, CI #2727 and soak #29 SUCCESS, not merged.
- `design/compact-l2-evidence-storage`: head `12b2f290bdd4...`, PR #36 Draft/open, CI #2791 FAILURE.
- PR #35 restore hardening, PR #34 BTC paper valuation and PR #32 transaction security guard remain Draft/open. PR #32 remains paused; do not merge it without explicit user permission.

### Backup and Railway verification

- GitLab source backup run #7 (ID `51627493081`) and monitor run #5 succeeded on 2026-12-24.
- Exact GitLab remote SHA checks: `foundation/modular-bot` = `759abf4992de35aa10ef935aba92b1c3cbc547ef`; `feature/btc-paper-valuation-history` = `9b0ff3b3e84f2a6127c783ce0b7a7e46ab468ac7`.
- Actual GitLab workflow schedule is 16:07 UTC daily and current `SOURCE_REFS` contains only those two branches plus tags. The three market-data branches above were not included in today's backup. The backup policy document had stale schedule/scope details and was corrected.
- Cloudflare R2 workflow is manual-only; no deployed Worker, bucket upload or restore has been verified. A 30-day pruning command in workflow source is not proof of an active R2 backup.
- Main Railway project API and PostgreSQL are Online with no active issues. Separate `btc-feed-soak-20261219` test environment has no active service deployments; Railway was not used for the soak. Workspace current-period usage was $0.09, current bill $0.00 and remaining trial credit $4.49.
- AIH/Model Intelligence remain paused; no real trading or transaction execution was enabled.

### Current project stage and next steps

The project is at the stage of **independent market-data source qualification and isolated feed soak testing**. The first 15-minute Coinbase/Kraken BTC:USD public-feed soak passed, but long-run stability, multi-pair coverage, main-collector failover, Paper Trading and strategy profitability remain unproven.

Next:
1. Correct the one malformed-Kraken test expectation in PR #36 and rerun full CI to SUCCESS.
2. Preserve important contents of soak artifact #29 before its two-day expiry; do not assume it is independently backed up.
3. Review compact-L2 storage benchmark and address the observed ~264 MiB/15-minute DB growth.
4. Extend isolated soak gradually (1h, 6h, 24h), measuring reconnects, heartbeat freshness, cursor continuity, missing/duplicate events, L2 chain integrity, latency and storage growth.
5. Add the three experimental market-data branches to GitLab backup coverage and verify each remote SHA.
6. Prove a single strict market-data quality/failover gate across Coinbase/Kraken/Bybit/OKX, with matching venue/instrument/quote lineage and fail-closed behavior when all sources are stale or invalid.
7. Only then integrate validated feeds into the main analytics collector; keep CEX read-only and DEX execution separate.
8. Return to long-duration Paper Trading only after market-data qualification. No live execution.

A detailed audit is stored at `docs/PROJECT_STATUS_AUDIT_2026-12-24.md`. Backup policy and recovery pointer were updated in the same documentation maintenance sequence.


## 2026-12-24 — Восстановление истории open-source trading bots и правило обновления архива каждые 20 минут

### Пользователь
да просмотри,ты использовал инфу по этим ботам,и я помню-тебе удалось существенно сократить занимаемое место,почаще обновляй историю переписки,ты теряешь ход работы,пересохраняй тогда каждые 20 мин поверх(обновляй фаил переписки),внеси это правило себе,делай

### Ассистент — подтверждённые исторические результаты
Повторно проверены сохранённый транскрипт и GitHub-история канонической ветки `foundation/modular-bot`.

1. **Исследование торговых движков действительно выполнялось 18.12.2026.** Документ `docs/OPEN_SOURCE_TRADING_ENGINES.md`, commit `3139b5a2d987e73b484faa84084650e1f4117af6` (+131 строка), содержит сравнение Freqtrade, Hummingbot, Jesse, NautilusTrader, OctoBot и CCXT, их роли, режимы backtest/paper/dry-run, лицензии и архитектуру безопасной интеграции. Выбран подход: отдельные изолированные version-pinned процессы, узкий adapter contract, центральные risk/policy gateway, аудит и единая отчётность. Сторонние движки не установлены; live execution не разрешён.
2. **Подтверждённое сокращение накопления записей:** commit `1f7bb8c3e80e0c5f5958c0978a863bbcff20cce1`, PR #24, ввёл ежедневное удаление только отправленных (`sent`) записей Telegram `notification_outbox` старше 90 дней; записи `pending` и `sending` сохраняются. Добавлены bounded newest-first API и тесты retention. CI run `50186982837` прошёл. Это ограничивает рост этой таблицы, но не является доказательством сокращения всей базы данных или размера файлов БД.
3. **Подтверждённая оптимизация памяти при чтении истории:** commit `721eb71eee0848e59bc01085d1c9f924b563466b` изменил Paper Observer: вместо загрузки всех ORM snapshot rows в список читается только scalar equity через streaming; drawdown рассчитывается инкрементально. Это снижает потребление RAM при длительных DEMO-запусках, но само по себе не уменьшает объём хранения на диске.
4. Ветка также содержит ранние меры ограничения хранения/мониторинга и очистки, но для заявления о существенном сокращении размера всей БД требуется отдельное сравнение фактических объёмов до/после и проверка retention всех крупных таблиц. Не смешивать уменьшение RAM, ограничение числа старых записей, сжатие артефактов и реальное уменьшение файла базы.

### Новое обязательное правило ведения истории
По просьбе пользователя: во время активной работы над проектом обновлять `docs/CHAT_TRANSCRIPT.md` примерно каждые **20 минут**, записывая накопившиеся сообщения, подтверждённые действия, точные результаты, ветки/коммиты/CI/backup IDs, нерешённые вопросы и следующие шаги. Обновлять существующий файл поверх (append/update), а не создавать новый файл на каждый интервал. После каждой записи читать файл обратно и проверять наличие новой записи. Не ждать завершения крупной задачи. Если GitHub недоступен или запись/проверка не удалась — сразу сообщать, что архив не обновлён. Правило сохранено в памяти ChatGPT; оно не означает автоматическую фоновую синхронизацию между сообщениями или во время отсутствия активной сессии.

### Текущая оговорка
Найденные commits подтверждают ограничение роста notification outbox и оптимизацию RAM Paper Observer. Они не подтверждают пока конкретную цифру, насколько пользовательская база данных или общий объём GitHub artifacts был сокращён. Следующий аудит должен пройти по всем таблицам с временными рядами, логам, outbox, snapshots, order-book evidence, CI artifacts и Actions retention; отдельно измерить объём до/после и проверить, что retention не удаляет нужные аудиторские данные.


## 2026-12-24 — Повторное исследование открытых торговых систем: аналитика, рыночные данные и хранение

### Запрос пользователя
Повторно изучить исходники и документацию доступных торговых ботов — принципы аналитики, архитектуру кода, сохранение и использование баз данных и входящей информации. Полезные находки складывать отдельно для последующего рационального применения.

### Источники и проверенные практики
Проведён повторный поиск по официальной документации Freqtrade, Hummingbot, NautilusTrader, Jesse и OctoBot. Сохранены ссылки на первоисточники в исследовательских документах.

1. **Freqtrade:** исторические OHLCV/trades поддерживают Feather/Arrow, JSON, gzip JSON и Parquet для OHLCV; обновление истории может докачивать недостающие диапазоны. Есть reduce_df_footprint для float32/int32 аналитических dataframe, но это не следует переносить на финансовый ledger/точные цены/количества. Есть lookahead-analysis и recursive-analysis для поиска утечки будущих данных и проверки устойчивости индикаторов к startup/warmup длине.
2. **Hummingbot:** архитектура разделяет venue connector, источник данных, OrderBookTracker и order book; обновления snapshot/diff должны проверяться по native timestamp/nonce/sequence. Market Data Collector сохраняет настраиваемые снимки рынка и стакана в SQLite. Sampled snapshots для долгосрочной аналитики следует отделять от raw L2 evidence, нужных для точной реконструкции.
3. **NautilusTrader:** ParquetDataCatalog использует Arrow-схемы и сжатое колоночное хранение для research/backtest/live data; потоковый writer может staging в Feather и продвигать завершённые данные в Parquet. Важны схема, UTC и точность timestamp; SQL mapping может обрезать субмикросекундную точность.
4. **Jesse:** research API импортирует, хранит, читает и строит графики свечей; каноническая база — 1m candles, более высокие таймфреймы генерируются. Backtest отчёт включает net profit, max drawdown, Sharpe/Calmar/Sortino, equity/underwater графики, monthly heatmap и trade P&L distribution.
5. **OctoBot:** replay исторических данных использует те же каналы, что live pipeline, с управляемым симуляционным временем и порядком обработки; исторические наборы — SQLite .data, запись через временный .part и атомарное переименование после завершения; replay использует хронологические кэши, которые можно сбрасывать между прогонами.

### Созданная отдельная исследовательская папка
Путь: docs/research/open_source_bots/ в foundation/modular-bot.

Файлы:
- README.md — обзор библиотеки, источники и ограничения.
- DATA_STORAGE_AND_DATABASES.md — разделение OLTP ledger и аналитической истории, Parquet/Arrow, SQLite, atomic publish, cache, retention, benchmark checklist.
- MARKET_DATA_PIPELINES.md — venue-native sequence gates, snapshot/diff state machine, sampled vs raw L2, causal replay, canonical event envelope и quality metrics.
- ANALYTICS_AND_VALIDATION.md — no-lookahead, recursive indicator stability, warmup, fees/slippage, out-of-sample, drawdown/tail risk и воспроизводимость.
- ADOPTION_MATRIX.md — приоритеты, условия внедрения, тесты, метрики и запреты.

GitHub commits:
- README: 8048fa58dd8d6d254365c69fd8b042dc7a00bc54
- Storage: fb1591456d1761a5912e88de5dcffdf21ca72c16
- Market data: f77fde688b7e09e4ed940acec3ddc6c6e1be6b34
- Analytics: e056583276716359220b12ae44f0c387d4c1f9ff
- Adoption matrix: 7d85f9e0f7f067904b5dc5cb79142e4cc7d36031

Все пять файлов прочитаны обратно из GitHub после записи; заголовки и содержимое получены. Это подтверждает сохранение файлов в канонической ветке, но не подтверждает независимый backup: GitLab/R2 coverage отдельно проверить.

### Важные выводы для нашего проекта
- Не смешивать authoritative transactional ledger (точные денежные значения, fills, fees, P&L, audit) с высокообъёмной аналитической историей.
- Рассмотреть Parquet/Arrow для закрытых исторических сегментов OHLCV/trades/L2 после benchmark, но не заменять им активное OLTP состояние.
- Для L2 разделять raw evidence (replay/incident/qualification) и sampled depth (долгосрочные liquidity analytics).
- Ввести manifest/version/checksum/coverage для исторических датасетов; staging и atomic promotion для завершённых файлов.
- Инкрементально докачивать только пропуски; не скачивать повторно всю историю.
- Сохранить строгие native sequence/checksum gates по каждому venue; fail-closed при stale/gap/malformed book.
- Добавить стратегиям автоматические no-lookahead и warmup/recursive stability tests.
- Все storage-оптимизации измерять на одном representative dataset: bytes, CPU, RAM, write/read latency, compaction overhead, exact decimal/timestamp fidelity, replay equality and recovery.

### Ограничения этой работы
- Никакой код приложения, схема production DB, настройки Railway или торговое исполнение не менялись.
- Ни один сторонний бот/пакет/контейнер не устанавливался и не запускался.
- Исследовательские документы — не разрешение на внедрение. Для каждого кандидата нужен точный source/version/license/security review, отдельное предложение, тесты, benchmark, CI и подтверждённый backup.
- Наблюдавшийся 15-минутный soak (~264 MiB DB и ~49.4 MiB compressed artifact) остаётся baseline для будущего storage benchmark; никаких новых цифр экономии не заявлено.

### Следующие шаги
1. Сверить текущие таблицы и файловые хранилища проекта с adoption matrix; найти уже реализованные меры, не дублировать их.
2. Измерить рост по классам данных и выделить самые объёмные таблицы/артефакты.
3. Сравнить текущий compact-L2 подход с сегментированным Parquet/Arrow прототипом на идентичной выборке.
4. Проверить GitLab backup coverage для новой исследовательской папки и экспериментальных веток; не считать R2 действующим до подтверждения upload/restore.
5. Только после измерений подготовить отдельный план изменений; production code и merge не трогать без явного согласования.


### Дополнительная проверка исходников (24.12.2026)
После чтения документации выполнена точечная проверка upstream исходников GitHub:
- Freqtrade `freqtrade/data/history/datahandlers/featherdatahandler.py`: Feather handler использует ArrowDataHandler и записывает Feather с LZ4 compression, level 9. Это кандидат на benchmark, не гарантия минимального размера и не перенос в денежный ledger. Source: https://github.com/freqtrade/freqtrade/blob/develop/freqtrade/data/history/datahandlers/featherdatahandler.py
- Hummingbot `hummingbot/core/data_type/order_book_tracker.py`: реализованы ограниченные rolling latency samples (deque maxlen 100), выборочная запись детальной latency (по умолчанию 1 из 10 сообщений), при этом счётчики processed/rejected и min/max поддерживаются для потока. Подходит как идея для bounded telemetry, не для sampling raw market events/audit. Source: https://github.com/hummingbot/hummingbot/blob/master/hummingbot/core/data_type/order_book_tracker.py
- Jesse `jesse/research/candles.py`: research API имеет явные временные границы, warmup count и caching flag; store_candles проверяет NumPy input и 1m cadence. Для нас полезна валидация canonical timeframe на входе; нужно усилить проверку всех последовательных timestamps на gaps/duplicates/out-of-order. Source: https://github.com/jesse-ai/jesse/blob/master/jesse/research/candles.py
- NautilusTrader docs: Parquet catalog указывает Zstd level 1, batch size 10,000, max row group 131,072, защиту от overlapping writes, consolidation с gap/overlap checks и ограничения 256 MiB stored / 512 MiB decoded для некоторых file operations. Это задаёт конкретные параметры benchmark и показывает, что compressed files всё равно могут требовать существенную RAM при compaction. Source: https://nautilustrader.io/docs/latest/concepts/data/catalog/

Исследовательские документы дополнены этими source-level findings и повторно прочитаны из GitHub:
- Storage source findings commits: ed13f5f921594b11a580c5a54fead163fda61bf1, a52b1171ed120741a6f4260f98243fc95fbb1c41
- Market-data source findings: 533fc517094ed4152311cd960da5b9bea7cde3c9
- Analytics source findings: 437d686ef81f86974b4b67244d23e553f96ad7ab

Ни один исходный код стороннего бота не копировался в приложение; ни один пакет не устанавливался и не запускался. Результаты остаются отдельной исследовательской библиотекой.


## 2026-12-24 — Глобальное исследование торговых ботов, советников и quant-платформ (расширенный проход)

### Запрос пользователя
«найди именно популярные проекты торговых ботов,советников итп по всем странам,может быть по рейтингам,с открытыми исходниками,просмотри сам код в них,логику,аналитику,сбор данных,страхование от неудачных сдело,защиту итд,чем больше найдешь проектов и изучишь код,тем лучше,потом сохрани полезное,делай»

### Метод исследования
- Поиск выполнен по глобальным GitHub проектам, curated-листам и известным экосистемам США/международного quant research, Китая/Восточной Азии, Европы/UK, crypto-native, Forex/MetaTrader.
- GitHub stars, forks, license, default branch и pushed_at снимались через GitHub repository metadata на 24.12.2026. Stars используются только как discovery/popularity signal, не как доказательство качества, безопасности или прибыльности.
- Для source review открывались конкретные upstream-файлы по immutable commit SHA; документы содержат точные ссылки на просмотренные файлы и commit.
- Не устанавливались и не запускались сторонние боты/пакеты/контейнеры. Не передавались API keys, credentials или приватные данные. Никакие production/DB/Railway/CI/trading settings не менялись.

### Охват
Обнаружено более 25 проектов/кандидатов; точечный source-level review выполнен для более чем 20 проектов/компонентов:
Freqtrade, Hummingbot, NautilusTrader, QuantConnect LEAN, vn.py, WonderTrader, HFTBacktest, StockSharp (важно: текущая лицензия proprietary, это не open source), Qlib, vectorbt, Backtrader, QuantStats, FinRL, Jesse, QUANTAXIS, Hikyuu, RQAlpha, Vibe-Trading, TradingAgents, CCXT, AKShare, Riskfolio-Lib, Backtesting.py, EA31337.
Также обнаружены кандидаты для последующего исследования: OpenBB, PyPortfolioOpt, skfolio, cvxportfolio, zipline-reloaded, bt, Gekko, Zenbot и др. Gekko/Zenbot/Backtrader/HFTBacktest/Superalgos имеют устаревшие даты активности в текущем snapshot; требуется повторная проверка поддержки до выбора зависимостей.

### Главные source-level находки

1. **Freqtrade:** StoplossGuard считает серию закрытых убыточных stop-loss/liquidation trades и может создавать pair/global lock; MaxDrawdown рассчитывает drawdown за заданное окно; CooldownPeriod блокирует повторный вход после закрытия сделки. Это entry circuit-breakers, а не гарантированное закрытие уже открытых позиций.
2. **Hummingbot:** ClientOrderTracker разделяет active/cached/lost orders, хранит bounded TTL cache, поддерживает восстановление in-flight order tracking из serialized state; отсутствие ордера в одном ответе не сразу означает terminal/lost. OrderBookTracker использует bounded rolling latency sample и sampled telemetry, но raw market evidence sampling делать нельзя.
3. **NautilusTrader:** центральный RiskEngine располагает max-notional-per-instrument, submit/modify throttlers и reservations; DataEngine отделяет subscription ownership от upstream feed health/book completeness; protection price использует checked fixed-point arithmetic и отказывает при отсутствующих bid/ask/overflow/непредставимой precision.
4. **LEAN:** portfolio high-water drawdown model и sector exposure model показывают отдельные контуры защиты; drawdown triggers liquidation targets, но не гарантирует fill при venue outage/gap/reject.
5. **vn.py:** event-driven MainEngine, gateways и нормализованные модели tick/order/trade/position/account; модели содержат float поля для цены/количества, поэтому не копировать напрямую в authoritative money ledger.
6. **WonderTrader:** простая risk monitor логика различает intraday DD и multi-day DD, снижает volume scale или отключает его при пороге; data reader версионирует compressed blocks и умеет конвертировать старые layouts; MatchEngine моделирует queue/fill. В одном месте update_lob обнаружено подозрительное присвоение bid-side quantity через askqty; это только подозрение из чтения кода, не воспроизведённый баг — код не копировать.
7. **HFTBacktest:** RiskAdverseQueueModel двигает очередь только по реальным сделкам на уровне цены; ProbQueueModel моделирует вероятное движение по trade + depth changes и предотвращает double count; latency модель разделяет request→exchange и exchange→client и может интерполировать исторические latency rows. Репозиторий не обновлялся около года на дату snapshot — проверять maintenance.
8. **StockSharp:** богатая таксономия risk rules (PnL, order frequency, volume/price, slippage, commissions, position size/time, exposure); CacheableMarketDataStorage инвалидирует cache по instrument/type/date после write/delete. Но LICENSE явно proprietary custom notice, не open source; только дизайн reference.
9. **Qlib / vectorbt / Backtrader / QuantStats / FinRL / Jesse / QUANTAXIS / Hikyuu:** изучены отдельные data/backtest/analytics paths. Полезные идеи: calendar and provider cache, vectorized sweeps, bounded buffers, benchmark-paired returns, DRL research wrappers, warmup/candle date bounds, explicit adjustment-factor datasets and scoped data loading.
10. **CCXT:** shared rateLimit, endpoint-cost throttling, market metadata caching, bounded retry for REST order-book snapshot, L2 aggregation. Это не заменяет venue-native sequence/checksum gates.
11. **AKShare:** общий HTTP layer с typed errors, global timeout/proxy, exponential backoff+jitter по transient status/transport errors, распознавание provider-specific IP bans/anti-bot blocks и отказ от повторных запросов, которые продлевают блокировку.
12. **Riskfolio-Lib:** CVaR, CDaR, EDaR, drawdown, ulcer index, risk contribution, factor risk contribution и portfolio constraints; это аналитика/оптимизация, не торговый сигнал.
13. **Backtesting.py:** индикаторы доступны постепенно через next() и backtest ждёт warmup без NaN; warmup меняет effective sample; AGPL-3.0.
14. **AI research systems:** TradingAgents и Vibe-Trading могут быть источниками идей для структурированных research reports и source provenance, но не доказательство торгового преимущества и не исполнители. AIH и AI Model Intelligence/Orchestration остаются на паузе; никакой интеграции/API/расходов не начинать.

### Важные лицензионные находки
- StockSharp LICENSE — proprietary custom terms; не open source.
- RQAlpha source включает custom restriction: коммерческое использование и производные продукты требуют разрешения RiceQuant; GitHub API license field = NOASSERTION.
- vectorbt — Apache 2.0 + Commons Clause; обычное ожидание от Apache не применимо, коммерческий hosted service может попасть под ограничения.
- Backtesting.py — AGPL-3.0; Backtrader, Freqtrade, OctoBot, EA31337 — GPL-3.0; NautilusTrader — LGPL-3.0.
- Hummingbot/LEAN — Apache-2.0; vn.py/QUANTAXIS/WonderTrader/Jesse/CCXT/AKShare — MIT; Hikyuu — Apache-2.0; Riskfolio-Lib — BSD-3-Clause; QuantStats — Apache-2.0.
- Ни одна библиотека не должна копироваться/встраиваться в коммерческий продукт до проверки конкретного файла, лицензии, dependency notices и distribution model.

### Созданные документы в docs/research/open_source_bots/
1. GLOBAL_PROJECT_CATALOG.md — 25+ проектов, popularity snapshot, страны/экосистемы, license metadata, exact source paths and immutable commits.
2. SOURCE_CODE_AUDIT.md — подробные findings по risk, market data, order tracking, execution simulation, analytics и AI research systems.
3. RISK_PROTECTION_PATTERNS.md — layered risk architecture: pre-trade gateway, pair/global locks, portfolio DD, exposure caps, reconciliation, execution and DEX-specific protections, tests.
4. LICENSE_SECURITY_AND_ADOPTION.md — license/security gate, restrictions and adopt/defer/reject classifications.
5. DATA_AND_PORTFOLIO_RESEARCH.md — CCXT/AKShare source review, retry/backoff/circuit breakers, Riskfolio tail-risk analytics and Backtesting.py warmup behavior.
6. README.md — updated index and project constraints.
7. ADOPTION_MATRIX.md — additional candidates for drawdown locks, risk gateway, exposure, order reconciliation, rate limiting, queue simulation, tail-risk and research-agent deferral.

### GitHub commits в foundation/modular-bot
- 113e28db24fe51b668e44c3487b22e91b351b4a5 — create GLOBAL_PROJECT_CATALOG.md
- 49c8820e7780913e5e9ac6d84790b98415132bfe — create SOURCE_CODE_AUDIT.md
- 8562466c0ae6ff4395c11f4e213d49b475a47c69 — create RISK_PROTECTION_PATTERNS.md
- d6a37cb6e2548e6ac8a00acfcc674afbf001e03d — create LICENSE_SECURITY_AND_ADOPTION.md
- 31ccf5140f66840cb14d64132eecb049a35cd81e — update research README index
- 3309c65673a786c6d95e649849c7aa6bb528106f — create DATA_AND_PORTFOLIO_RESEARCH.md
- 7290c6972e2c8c00a60f3e947268f36d48316408 — link new data/portfolio research in README
- ed916425d2d33a6941278ccbaf6f7aed7a6e147f — extend global catalogue with CCXT/AKShare/Riskfolio/Backtesting.py
- 2793fe11edf80c8d4e4725392d43e1fff61163e1 — add license notices for new projects
- dabf78e897d4f887b2bf6461a3c62726b6d7d8e6 — extend ADOPTION_MATRIX.md

### Проверка сохранения
После записи выполнено чтение обратно всех 7 исследовательских файлов из GitHub:
- README.md: 8,119 chars
- GLOBAL_PROJECT_CATALOG.md: 15,888 chars
- SOURCE_CODE_AUDIT.md: 20,630 chars
- RISK_PROTECTION_PATTERNS.md: 12,410 chars
- LICENSE_SECURITY_AND_ADOPTION.md: 12,336 chars
- DATA_AND_PORTFOLIO_RESEARCH.md: 9,493 chars
- ADOPTION_MATRIX.md: 8,659 chars

Все файлы вернули ожидаемые заголовки и содержимое. Текущий HEAD canonical branch foundation/modular-bot: `dabf78e897d4f887b2bf6461a3c62726b6d7d8e6`.

### Выводы и следующие шаги
- Главная архитектурная идея: central risk gateway + persistent order reconciliation + independent circuit-breakers; не пытаться свести всё к одному stop-loss.
- Для нашего read-only CEX market data: central rate-limit scheduler, provider-specific retry/cooldown, strict native sequence gates, raw evidence and provenance.
- Для аналитики: add candidate tail-risk metrics (CVaR/CDaR/EDaR, downside deviation, risk contribution), but keep optimizer offline and non-authoritative.
- Для paper/backtest: queue position, latency, partial fills, fees and slippage need conservative and sensitivity models.
- Не менять production/DB/Railway/trading code без отдельного аудита и разрешения; CEX remains read-only, DEX execution remains disabled.
- Независимая backup verification новых файлов и всех экспериментальных веток ещё не выполнена. Не утверждать, что GitLab/R2 backup уже содержит их.
- Исследование продолжается: следующий проход — более глубокие тесты и connectors Hummingbot/vn.py/CCXT, Nautilus reconciliation/adapter details, OctoBot/Superalgos internals, and additional portfolio optimization systems.


### Дополнительный source-code проход: OctoBot и Superalgos (24.12.2026)

После основного обзора продолжена проверка внутренних модулей OctoBot и Superalgos.

**OctoBot** — commit upstream `55dbd2f48ae2613445cec85cf0efe4a01627bd3a`:
- `octobot/storage/db_databases_pruning.py`: если включён флаг лимита, run databases provider собирает размер и удаляет самые старые run databases после превышения max size. Это только шаблон для disposable backtest/run DB, не для authoritative ledger.
- `octobot/storage/process_bot_state_dumper.py`: периодически агрегирует exchange account state, пишет JSON во временный файл с PID/updated_at/next_updated_at и атомарно заменяет старый файл через os.replace; при ошибке пытается удалить временный файл. Полезный crash-safe snapshot pattern.
- `octobot/backtesting/minimal_data_importer.py`: candle arrays кэшируются в памяти по timeframe/symbol и фильтруются по timestamp. Это не streaming для неограниченной истории; кэш нужно ограничивать/разбивать.
- `octobot/storage/trading_metadata.py`: некоторые агрегированные показатели по exchange managers считаются средним значением; average per-venue drawdown не равен drawdown совокупного equity curve. Для общего портфеля нужно пересчитать time-aligned combined equity.
- `IndependentBacktesting` имеет отдельную опцию enforce_total_databases_max_size_after_run.

**Superalgos** — commit upstream `9f0fb59edd4bae7afa08d06c366e0bcb48103aec`:
- SingleMarketTradingBot и SingleMarketPortfolioBot: session initialization, upstream task-node validation, heartbeat, process timestamp, loop logging.
- PortfolioManagerTradingBotsInterface: check-in/check-out candle и event/formula message boundary между portfolio manager и bots.
- IncomingTradingSignals: разрешает signal references и собирает сигналы для текущей свечи.
- OutgoingTradingSignals: публикует signal envelope с unique ID, timestamp, formula value, context, candle OHLC/time и signal definition.
- Критический security finding: signal context formula исполняется через JavaScript eval. Нельзя запускать недоверенные workspace/plugin формулы без sandbox.
- DEX Wallets module умеет создавать кошелёк и импортировать mnemonic/private key через ethers. Не переносить key custody в нашу платформу; приватные ключи/seed phrases не должны попадать в data/research/strategy process. Live signing/broadcast остаются выключенными.

**Точная правка Hummingbot:** ClientOrderTracker считает not-found observations и в reviewed code переводит ордер в lost при `count > lost_order_count_limit`; default limit 3, поэтому в этом пути переход происходит на четвёртом not-found observation, а не строго на третьем. ExecutorBase также имеет forced-stop fallback, который best-effort отменяет outstanding orders и сохраняет уже исполненную экспозицию как position hold для восстановления, а не притворяется, что позиция закрыта.

### Дополнительные GitHub commits канонической ветки
- f6ab5e33850bba00090c0ecb176e762686815446 — расширен SOURCE_CODE_AUDIT.md: OctoBot и Superalgos internals.
- 0e648e739b7c3724f5a5edc2a282ada1442321f6 — обновлён GLOBAL_PROJECT_CATALOG.md: OctoBot/Superalgos отмечены как source-reviewed, добавлены ссылки на конкретные файлы.
- 8f7166dd58af88a77b20e9bec2a319ecf9eaac57 — обновлён README index.
- 14b61f47981fb0aceda8bf11b21454be2880f17b — уточнён точный Hummingbot lost-order threshold и forced-stop behavior.

Текущий canonical branch head после этих записей: `14b61f47981fb0aceda8bf11b21454be2880f17b`. Повторную readback-проверку transcript и research docs выполнить перед завершением следующего пакета работы.


### Дополнительный source-code проход: стратегия, backtest и storage drivers (24.12.2026)

Ещё один проход по конкретным файлам расширил проверку логики стратегий и pre-trade validators.

- **Freqtrade IStrategy**: декларативные поля для minimal ROI, stoploss/trailing stop, max_open_trades, long/short, entry/exit order type, time-in-force, process_only_new_candles, startup_candle_count; position adjustment выключен по умолчанию. Полезно сделать параметры стратегии видимыми/валидируемыми в registry и ограничивать position adjustments.
- **Freqtrade Backtesting**: устанавливает dry_run=True, учитывает per-pair tick size, liquidation price, run IDs, rejected signals и анализ результатов. Стратегия должна видеть только прошлые/текущие свечи по шагам; warmup должен быть частью отчёта.
- **FreqAI**: feature pipelines, training queue, model metadata, persistence, correlation dataframes и train/inference timing. Только исследовательский образец; AI modules проекта остаются paused.
- **RQAlpha PriceValidator/CashValidator**: проверяет limit-up/down и доступные деньги с учётом estimated transaction cost до submission; возвращает explicit rejection reason. В price validator используется округление до 4 знаков и есть TODO по переносу rounding в data source — не копировать в crypto с индивидуальными tick sizes. Коммерческие ограничения RQAlpha остаются.
- **vn.py BaseDatabase**: abstract interface для save/load/delete/overview баров и тиков, dynamic driver import, SQLite fallback при отсутствии driver, явная timezone conversion. Load возвращает list, поэтому очень длинные периоды могут создавать RAM pressure; silent fallback должен быть видим в health status.

Новые ссылки добавлены в GLOBAL_PROJECT_CATALOG.md и SOURCE_CODE_AUDIT.md.

### GitHub commits
- 8144c13b1b8c45882a91f56916a826d4b38116b — source audit: strategy contracts, FreqAI, RQAlpha validators and vn.py database interface.
- 311bc003cc673312a7f0a9bca47aa249f30e3377 — catalogue: add exact source links for these modules.

Исследовательская работа по-прежнему read-only: сторонние пакеты не устанавливались, никакой code execution на проектах не выполнялся, наши production modules/DB/Railway/credentials/execution не менялись.


### 25.12.2026 — создание постоянной базы знаний и изолированных прототипов

По прямому одобрению пользователя начато расширение справочной базы по открытым торговым/квантовым системам. Работа выполняется на отдельной ветке `research/knowledge-base-expansion`, созданной от `foundation/modular-bot`; изменения не влиты в каноническую ветку и не затрагивают production.

**Новые материалы в `docs/research/open_source_bots/knowledge_base/`:**
- `INDEX.md` — назначение базы, confidence labels, guardrails и порядок использования.
- `PORTFOLIO_OPTIMIZATION.md` — source-level обзор PyPortfolioOpt и cvxportfolio, portfolio constraints, turnover, covariance risk, проектные предложения и validation checklist.
- `POSITION_SIZING_AND_EXECUTION_RISK.md` — размер позиции, комиссии/проскальзывание, независимые защитные слои, сценарии отказов и ограничения stoploss.
- `SOURCE_PROVENANCE_AND_LICENSES.md` — upstream пути, blob SHAs, license notes, границы фактической проверки и security checklist.
- `RESEARCH_MAINTENANCE_POLICY.md` — правила повторного использования базы, pinning, revalidation и code prototype gates.
- `prototypes/risk_budget.py` — оригинальный изолированный Decimal-based spot sizing reference prototype; не копия стороннего кода, не подключён к бирже/кошельку/платформе.
- `prototypes/test_risk_budget.py` — детерминированные unit tests.

**Source-level проверка в этом проходе:**
- PyPortfolioOpt `efficient_frontier.py`, blob `04e9d627deee532cbbdc366785809034f2b3f663`: weight bounds, covariance/return validation и solver/objective structure.
- PyPortfolioOpt `objective_functions.py`, blob `b7d14ce1dcd4793bbf4f550e34f6a4af4d8457ad`: variance, return, Sharpe, L2, quadratic utility, simple L1 turnover transaction-cost objective and tracking error.
- cvxportfolio `constraints/constraints.py`, blob `9b12ffe722de5973c28269dd6b66ed98303b373a`: long-only, leverage, factor, weight, participation-rate and turnover constraints.
- cvxportfolio `risks.py`, blob `0ba7c9d8ed48e072c44105ea308d20c4d0715279`: covariance model, PSD projection/factorization and time-varying forecast structure.
- cvxportfolio source headers explicitly state GPL-3.0; do not copy implementation into the project without license review.
- EA31337 README, blob `07229ea1ad1c84e4559ad06d9ceacce269aabd55`, documents multi-timeframe advisor structure, risk/stop controls and demo/backtest guidance; this is README-level review only, not a deep MQL source audit.
- skfolio identified as a portfolio optimization / risk-model candidate (BSD-3-Clause advertised); source implementation not yet inspected.

**Prototype validation:** code was executed in an isolated temporary directory with Python standard library only. 7 deterministic unit tests passed (risk cap, notional cap, available balance cap, step rounding, zero-risk rejection, invalid fraction, float rejection). An initially incorrect expected quantity in the test fixture was caught and corrected before finalizing. This test is not CI and is not production validation.

**Important limitations:** sizing model is deliberately simplified; it does not include gap loss, nonlinear impact, partial fills, pool/THORChain-specific fees and delays, MEV, funding, borrow, liquidation or cross-asset correlation. It is not approved for live execution. No external packages installed, no third-party code executed, no production DB/schema/runtime/Railway/credentials changed, no transactions sent.

**Commits on research branch:**
- 71443c82cd7a634f99bef4dacd80a1e38d523075 — knowledge base index.
- 5261a7489d598a79573f82976fc4ebd2af8dd24e — portfolio optimization source review.
- df8f67826529dabd75e355687c0f3abaea6600a5 — position sizing and execution risk notes.
- 29d2f05fe71b808df1c68f4a03e49218656a6db6 — source provenance/license ledger.
- e5562a76d6c0c916b19d5aeee39cca811749f758 — research maintenance policy.
- 54a35dea9ce5ed366d6a4df118ea547f783357fb — original Decimal sizing prototype.
- 18f1c8e40d68baac12c446c922a3cc38160d23fb — unit test file (then corrected in a follow-up commit).
- 330f0cf912f1312221485e642893779f37fbae19 — correct expected quantity test fixture.
- b2ab8769027d16a754154e2149d4c2de8e8beebd — link knowledge base from research README.

Следующий этап: глубже проверить source/tests для skfolio, PyPortfolioOpt constraints/HRP, cvxportfolio transaction costs and simulator, Zipline Reloaded execution/commission/slippage, EarnForex Position Sizer MQL logic, then DEX/AMM execution safety (slippage, pool depth, route expiry and defensive MEV handling). Continue updating this transcript during active work at approximately 20-minute intervals. Independent backup of this research branch is not yet verified.


### 25.12.2026 — portfolio source deep dive, THORChain quote safety and DEX research

Продолжена работа в изолированной ветке `research/knowledge-base-expansion`.

**Дополнен portfolio optimization source review:**
- skfolio `src/skfolio/optimization/convex/_mean_risk.py`, upstream commit `f12502222bce8f38522a54537272beee593bdd20`, blob `56b2f3792b046537e548d99a6a18aef0f3f00e0f`, SPDX BSD-3-Clause. MeanRisk documents minimize-risk, maximize-return-under-risk-limit, maximize-utility and maximize-ratio objectives; supported risk measures include CVaR, EVaR, worst realization, CDaR, max/average drawdown, EDaR and Ulcer Index. Also supports weight/budget/long-short/cardinality/turnover/transaction-cost constraints.
- skfolio backtesting guide, blob `004f72450629e7d93de521035ef92dca4d8a76a4`, distinguishes target weights vs drifted holdings and arithmetic vs compounded wealth. Reports must declare whether they measure allocation skill or realized strategy performance; drawdown convention changes accordingly.
- cvxportfolio `costs.py`, blob `4477807cbf6d17cb9ed2a4925eeffaf7bfd9e246`: transaction cost model includes proportional traded value, volatility/volume nonlinear impact approximately `sigma * |x|^(3/2) / sqrt(V)`, and a bias term; optimization uses forecast volume, simulator uses realized volume; missing volume rejects impact calculation.
- cvxportfolio `simulator.py`, blob `2db444754a937780764ed2974d972c57e0b6eed7`: separately supports max fraction of realized volume, minimum trade value rejection and trade rounding. These are not substitutes for order-book L2 or AMM pool depth. Source license GPL-3.0; ideas only, no code copied.
- Zipline Reloaded current README snapshot says maintenance is limited to bug/security/compatibility fixes and new feature development moved to ML4T Backtest; Zipline itself downgraded as an active development candidate.

**DEX / THORChain research:**
- Official THORChain developer docs: asset notation CHAIN.SYMBOL, quote amounts at 1e8 base units, indicative quotes with expiry, quote endpoint rate limit 1 req/sec/IP, quote should be refreshed before a future user-confirmed transaction.
- Fee breakdown: inbound network, liquidity/swap, affiliate and outbound; failed/refunded swap can still incur source-chain refund/outbound fee. Quote must include any affiliate parameters that a future integration would use. Validate `recommended_min_amount_in` and preserve fee asset/amount separately before conversion to common numeraire.
- Streaming swaps split execution by interval and quantity to reduce pool slip but extend exposure/completion time; official docs state max stream length 14,400 blocks (up to 24h, network dependent).
- Uniswap official docs: minimum output, maximum input, transaction deadline, route simulation, gas-aware routing, private swap protection and strict slippage limits are defensive integration patterns. Private submission is not a guarantee of zero MEV or successful execution.
- Hummingbot ArbitrageExecutor source: `hummingbot/strategy_v2/executors/arbitrage_executor/arbitrage_executor.py`, blob `140b546dc5afdfbc421c1c8eeb3e233bde3ffa68`. It checks balances, fetches amount-aware buy/sell prices in parallel, normalizes quote assets via rate oracle, estimates fees and AMM gas, thresholds net profitability, then sends two market orders and tracks completion. This demonstrates leg risk: two concurrent legs are not atomic; one can fill while the other fails/partially fills. Not approved for integration; CEX remains read-only.

**New file:** `docs/research/open_source_bots/knowledge_base/DEX_SWAP_SAFETY_AND_ARBITRAGE.md` plus updates to INDEX and source provenance ledger.

**Exact prototype validation:** the committed `risk_budget.py` and corrected `test_risk_budget.py` were reconstructed in a temporary isolated directory and run with Python standard library. All 7 unit tests passed. No exchange/chain/network access, no secrets, no package install, no transaction execution.

**Latest commits in research branch:**
- fc656983c49a032873f30e4ddba134138beffa03 — expanded portfolio optimization source notes.
- 4a50fa9e8d0a5640fb566044d4f8651de1af70c0 — execution-cost and turnover findings.
- 95aa715e8ee46d64ac3347ba51db8a39bef86496 — source provenance updates.
- 4b422b5bfec7c325e42386c21560b406f1df1f17 — DEX/THORChain safety document.
- fddaedacabd78fc6d8fd05af2e6d335489b3c474 — index updated.
- 8044c2c93ee0d8e9d9a497e54a81e2971bf177d7 — provenance updated for DEX and arbitrage.

No production files, DB schema, Railway configuration, secrets, wallets or execution routes changed. No third-party code copied. Independent backup of this research branch remains unverified.


### 25.12.2026 — машинно-читаемый реестр базы знаний

Добавлен `docs/research/open_source_bots/knowledge_base/catalog.json` — структурированный реестр исследованных компонентов: идентификатор, проект, категория, репозиторий, лицензия, уровень доказательности, ревизия, точные пути/Blob SHA, наблюдения, потенциальное применение, статус adoption и ограничения. В первой версии 8 записей: PyPortfolioOpt, skfolio, cvxportfolio, Hummingbot ArbitrageExecutor, THORChain quote/streaming, Uniswap swap safety, EA31337 и Zipline Reloaded.

Индекс `knowledge_base/INDEX.md` обновлён ссылкой на JSON-реестр. JSON был повторно прочитан из GitHub и успешно разобран; в нём 8 записей, schema_version=1. Это делает базу пригодной для будущего поиска/автоматизированного аудита без повторного сбора одних и тех же сведений. Реестр не является allowlist на интеграцию.

Commit реестра: `073d3ccf3c0b684760176ccff42ed2365e6a4195`. Commit обновления индекса: `7decee858d999627d276c384e905f9fd4798334d`.


### Проверка состояния базы знаний перед паузой (25.12.2026)

- Повторно прочитаны из GitHub все 11 ключевых файлов research README, knowledge base, prototype/tests и transcript; каждый непустой, blob SHA получены.
- `catalog.json` повторно разобран как JSON: 8 структурированных записей.
- Сравнение веток: `research/knowledge-base-expansion` ahead of `foundation/modular-bot` by 20 commits, behind 0; base commit `7f3bd1e2ee7af3b9585fd9c42fb181267efe221d`. Изменения изолированы в research branch, merge не выполнялся.
- Для последнего transcript commit push-triggered workflow runs не обнаружены; GitHub Actions CI для этой ветки не запускался. Локально изолированный prototype test suite: 7/7 passed.
- В доступных инструментах этой сессии не обнаружен GitLab/R2 backup connector; независимая резервная копия этой ветки не подтверждена. Не считать GitHub branch единственной достаточной backup-копией.
- Текущий последний commit research branch до этой записи: `5401b4e00262241b620b630d7476758efb9dd372`; следующий commit — transcript status update.


### 25.12.2026 — глубокий аудит NautilusTrader: риск-резервы, ambiguous orders и reconciliation

Продолжено пополнение отдельной справочной базы в ветке `research/knowledge-base-expansion`. Выполнен source-level review выбранных файлов NautilusTrader на pinned revision `d0439428ccd48fc9440e75405822e468923edfcd`.

**Изученные исходники и точные blob SHA:**
- `crates/risk/src/engine/mod.rs` — `fbfff3a0c23ddc201c14ba441e7c0b1e7a5b9d51`: per-order reservations для свободного баланса и позиции; резервы удерживаются до отражения в account/cache state; повторная проверка заменяет прежний резерв; позиционные лимиты учитывают открытые leaves и уже зарезервированное количество.
- `crates/execution/src/reconciliation/mod.rs` — `530e4886c97ab16e0475c9d2e13e052577a69118`: отдельные процедуры reconciliation order/fill/position, trade-ID dedup, synthetic adjustment IDs и position tolerance.
- `docs/concepts/execution/policies.md` — `7820c764d91489c8a12da50932a494d72cdc3691`: submit/modify/cancel не гарантируют exactly-once; повтор безопасен только при доказанной idempotency/dedup гарантиях venue на весь retry window; cache persistence может быть асинхронной и отставать от отправки; restart reconciliation не гарантирует полную историю.
- `docs/concepts/execution/reconciliation_runtime.md` — `5807db4c9114c1cdd2f60cdc21825d422c6429ec`: отдельные recovery budgets, RetainUnresolved, ambiguous submit не должен автоматически считаться закрытым по timeout.
- `docs/concepts/execution/reconciliation_startup.md` — `b3dc08916b363370640e0c228c4aa919a69b32b3`: explicit position report/explicit flat — авторитетны; отсутствие/null report не означает нулевую позицию; unresolved mismatch блокирует старт стратегий.

**Главные проектные выводы:**
1. До любого будущего внешнего send intent/outbox должен быть durable; отправка не должна опережать гарантированную фиксацию намерения.
2. После timeout — состояние UNKNOWN/UNRESOLVED, не REJECTED. Нельзя отправлять replacement, пока исходная заявка ещё может исполниться.
3. Повторять state-changing command можно только при проверенной venue-specific idempotency. Один и тот же client_order_id сохраняется для reconciliation.
4. Капитал резервируется атомарно до отправки; все стратегии используют общий budget/reservation ledger.
5. Order status, individual trade fills, fees и positions — отдельные источники/слои доказательств. FILLED status сам по себе не доказывает, что все fill events попали в позицию и PnL.
6. После restart сначала reconciliation; при существенной неопределённости risk-increasing деятельность не возобновлять.
7. HALTED и REDUCING различны: полный HALTED может блокировать даже protective exits, поэтому аварийная политика должна отдельно описывать запрет нового риска и разрешённые reduce-only выходы.

**Новый документ:** `knowledge_base/ORDER_SUBMISSION_AND_RECONCILIATION.md` с источниками, состояниями, failure matrix и требованиями к будущим тестам.

**Новый оригинальный prototype:**
- `prototypes/reconciliation_guard.py` — модель ambiguous submit, Decimal fills, dedup по trade ID, запрет overfill, проверка authoritative status и gating replacement.
- `prototypes/test_reconciliation_guard.py` — 10 тестов.
- Локальная изолированная проверка: `python -m unittest -v`, **10/10 PASS**. При старте Python показал не относящееся к тестам предупреждение warmup spreadsheet runtime; сам unittest завершился кодом 0. Ни сеть, ни биржи, ни кошельки не использовались.

**Обновлена база:** INDEX, catalog.json (9 записей, JSON parse проверен) и SOURCE_PROVENANCE_AND_LICENSES. Никакой код NautilusTrader не копировался; prototype написан отдельно, стандартная библиотека Python.

**Commits:**
- eee9518b663b2417ecbab0da66c2e57d12c3e148 — reconciliation research note.
- d0419699cb00c07e0917e48df29ee1695ec7a296 — original guard prototype.
- 8ef0bbc8b40b5bbe8653c929e0b1e227f406a5fc — 10 unit tests.
- 3460a52fcea7ec8169dc52ddca220b8d18ba4098 — index.
- 10771c963f5b1ef7486f7f1bafd14cacd5896153 — catalog.
- 5facc3beda92a987831affc772a610f71208946e — source provenance.

No production code/config/schema, Railway, secrets, wallets or execution routes changed. No dependencies installed. No live execution. Independent backup of research branch remains unverified.


### 25.12.2026 — дополнительные тесты NautilusTrader и Freqtrade risk protections

Проведён ещё один проход по upstream test suites, чтобы отличать реальные проверенные инварианты от описаний в документации.

**NautilusTrader tests:**
- `crates/execution/src/reconciliation/tests.rs`, pinned commit `d0439428ccd48fc9440e75405822e468923edfcd`, blob `80a7da5f806630e9b34e7a1aeb1ab1974b10dd05`: тесты reconciliation price precision, external order handling, inferred fills, position simulation и duplicate fill handling. В поиске обнаружен отдельный тест `test_reconcile_fill_report_duplicate_detected`.
- `crates/live/tests/integration/execution/manager/submission.rs`, blob `228adf5d43e16c248368e12cf540c9838fbb76f2`: интеграционные тесты submission registry, bounded recovery queries, сохранения identity, delayed acceptance и RetainUnresolved/ResolveLocally поведения.
- `crates/risk/src/engine/tests.rs`, blob `2fccc7e2f73de480ef770aeb664ad8623e7a2e95`: тесты арифметики risk increase, валютной совместимости, переполнений и invalid notional limit.

**Freqtrade protections source + tests:**
- pinned commit `98b7264b67284b0d5b50d6886e88d46528e5be31`.
- StoplossGuard source blob `4a7271cfecb5fb703ea03425d9bd387de59e41e6`: считает только закрытые сделки с выбранными exit reason (stoploss, trailing stop, stoploss-on-exchange, liquidation), при ненулевой прибыли меньше required_profit; поддерживает global/per-pair и optional side-specific lock. Это entry lock, а не закрытие открытой позиции.
- MaxDrawdown source blob `b528e2892579a9522259735384b9e44f4dd9cc10`: default ratios mode отличается от equity mode (абсолютные PnL и баланс на начало окна). Только global lock; порог строго `drawdown > max_allowed_drawdown`, равенство не блокирует. При ValueError функция возвращает None — fail-open поведение, которое нам копировать нельзя.
- Test file blob `2c8ef2c2d26630dbf248353f3e0fe81c4f3920b2`: тестирует lookback, per-pair/side filters, global locks, ratio/equity mode, одинаковую последовательность сделок с разными результатами режимов и strict threshold boundary.

Создан документ `knowledge_base/RISK_GUARDS_AND_CIRCUIT_BREAKERS.md`; обновлены INDEX, catalog.json (теперь 10 записей) и source provenance ledger. В реестре отражены уровень доказательности и ограничения лицензий. Freqtrade GPL-3.0: только идеи/тест-кейсы, исходный код не копировался.

**Новые commits:**
- 5ff81bbc0f0bd18d6a8dc7df040cd273f8e565b3 — Freqtrade risk guard audit.
- 98578b1fedb1430671ab38ff92da70add4302967 — index.
- 55d6206383b651a1774c2b692a5399f6ae6eeab9 — catalog.
- 3cdd26c0ce60e126a5ce24ccbf8f0978f6852e0d — Freqtrade provenance.

No production changes, no live trading, no new dependencies. Existing isolated reconciliation prototype tests remain 10/10 PASS.


### 25.12.2026 — optimizer fallback caveat from current skfolio docs

Дополнительно проверена актуальная официальная документация skfolio. Его fallback `previous_weights` при изменении investable universe исключает активы, которых больше нет, но сохраняет остальные веса без нормализации и без повторной проверки ограничений основного optimizer; часть капитала может остаться в cash. Это не следует автоматически считать безопасным fallback.

Для проекта зафиксировано требование: любой fallback allocation должен отдельно пройти проверки gross/net exposure, концентрации, cash residual, liquidity, доступного universe и всех hard risk limits. Если не проходит — не применять его автоматически; сохранить прежнее безопасное распределение либо блокировать новый риск. Дополнение сохранено в `knowledge_base/PORTFOLIO_OPTIMIZATION.md`.
Commit: `dca8fb73b6db5c133b1210c92502a0bdab09245c`. Источник: https://skfolio.org/user_guide/optimization.html (официальная документация, 25.12.2026).


### 25.12.2026 — position sizing fail-closed review, order-book integrity and storage research

Продолжено исследование в отдельной ветке `research/knowledge-base-expansion`. Сверены фактические head commits upstream, затем прочитаны выбранные исходники и тесты; ссылки в базе закреплены на immutable commits и blob SHA.

**Freqtrade — важная ошибка-паттерн для риск-шлюза:**
- Upstream commit `98b7264b67284b0d5b50d6886e88d46528e5be31`.
- `freqtrade/freqtradebot.py`, blob `dd174e20ea68c8cde41ba2476b79e29f387bfbdc`: `custom_stake_amount` обёрнут с `default_retval=stake_amount`.
- `freqtrade/strategy/strategy_wrapper.py`, blob `dd4827ec8b486773b4a638e99db68f51d427dc6e`: при исключении wrapper возвращает default.
- `tests/freqtradebot/test_freqtradebot.py`, blob `852441259706fc081c5728c4fefec6a915ead037`: явный тест с division-by-zero в sizing callback подтверждает, что вход всё равно происходит с исходным предложенным stake (2.0 в фикстуре).
- Вывод: полезная точка расширения, но fallback-on-exception нельзя копировать. Наш risk gateway должен возвращать NO_ENTRY на исключении/NaN/недостатке данных/неуспешном reserve, а не стандартный размер. GPL-3.0; код не копировался.

**Hummingbot — order-book integrity:**
- Upstream commit `3351adad0a09f6a57a202219d3e52fe794672421`.
- Tracker blob `5292380f04f91d3fba2ec377eada4f3ed16b54ed`; message blob `a158f4eb82ea6918ee80ae86eaebe284f454b8e2`; Cython order book blob `8142e432913935456b2dea8fdcb0b5859cb5359e`; tracker tests blob `a2217afc35eb3a2179c406e7c868eb2f93589434`.
- Общий tracker отбрасывает diff, если snapshot UID больше diff update ID, и ведёт метрики processed/rejected/queued/latency. Центральный `apply_diffs` применяет изменения и записывает last update ID, но сам не обеспечивает универсальную проверку непрерывности sequence ranges. Поэтому native sequence/checksum semantics должны проверяться в каждом venue adapter; универсальную схему нельзя навязывать без нормализации.
- Исследовательские статьи по spoofing/layering указывают на сочетание дисбаланса книги, высокой активности заявок, аномальных отмен и циклического изменения depth; это только набор признаков, не доказательство умысла. Отдельно записаны benign explanations и защита от false positives.

**Apache Arrow / Parquet:**
- Upstream commit `eaeda98717406b0a312af4433412153993ea7192`, source `python/pyarrow/parquet/core.py`, blob `6721eab9a06b5cc6feef947949d69e227db12b18`, Apache-2.0.
- Официальные docs подтверждают row-group pruning/statistics, batch-streamed dataset writing, configurable compression. Слишком мелкое partitioning/мелкие файлы создают metadata overhead. Для нашего workload выбор Snappy/ZSTD/LZ4, row groups и partition layout требует реального benchmark; Parquet — аналитическая история, не OLTP ledger.

**Новые документы:**
- `knowledge_base/ORDER_BOOK_INTEGRITY_AND_MANIPULATION_SIGNALS.md`.
- `knowledge_base/MARKET_DATA_STORAGE_AND_REPLAY.md`.
- Обновлены INDEX, catalog.json и SOURCE_PROVENANCE_AND_LICENSES.

**Новый оригинальный prototype:**
- `prototypes/order_book_integrity.py` и `prototypes/test_order_book_integrity.py`.
- Модель требует свежий snapshot, принимает только непрерывные нормализованные sequence ranges, игнорирует дубликаты, инвалидирует книгу при gap/stale/malformed diff и отдельно gate-ит signal freshness.
- Изолированная Python unittest-проверка: **10/10 PASS**. Проверка не подключалась к биржам/сетям, не устанавливала пакеты и не выполняла транзакций. Это reference model; native venue semantics/checksum и persistence ещё не реализованы.

**Commits этого прохода:**
- `a47c432f613bef4b25036ddb49796d064b458050` — order-book integrity/manipulation research.
- `a6b2c6e26582e7e6c1786e91ce08de697d1893a3` — market-data storage/replay research.
- `0623f967fbe917b3546f642ca5554ff63e67151a` — original integrity guard.
- `f7a52ae73aa84ebae0849731618a51f101639510` — 10 unit tests.
- `322ab01601133ebde510f931166cf9e73ba119a6` — updated index.
- `97b3551545061d14c21eb198890ed4e34da83e36` — updated catalog.
- `7ee920027ec86b327fa77b3efc5acc2863bde69a` — source provenance update.

Никаких изменений production-кода, DB schema, Railway, secrets, wallets, live execution или CEX execution. Исследовательская ветка остаётся отдельной; независимый GitLab/R2 backup ещё не подтверждён.


### 25.12.2026 — Binance Spot adapter continuity cross-check

Дополнительно проверен конкретный connector Hummingbot Binance Spot на pinned commit `3351adad0a09f6a57a202219d3e52fe794672421`:
- `binance_api_order_book_data_source.py`, blob `fd937ae4ea8fe52646e4ae96572c4e126ec3fa7c`.
- `binance_order_book.py`, blob `ad2a0f11b60b5e9f2a0a2a53329a95ad7f6a5b56`.
- tests: `ce1d56fb8ca97a860a009f67996d991e5326d48e` and `8f216c3c49973a7ee94029716b08356a9ec9f097`.

Парсер отображает Binance `U` -> `first_update_id`, `u` -> `update_id`, но в выбранном adapter + generic tracker/Cython apply path не обнаружена проверка sequence gap `U > local_update_id + 1` с обязательным resnapshot. Выбранные connector tests проверяют маппинг полей и получение snapshot, но не тестируют gap recovery. Официальная Binance Spot документация требует буферизовать websocket события вокруг snapshot, отбрасывать уже включённые в snapshot updates и сбрасывать книгу/перезапрашивать snapshot при пропуске sequence. Это записано как **scoped integration risk** для изученной версии, не как утверждение о всех Hummingbot connectors/releases. Никакой upstream код не копировался.

Документы и реестр обновлены. Commit IDs:
- `6664fc37c4a14bac75c5ea67669b3811419a2877` — Binance adapter gap audit in order-book document.
- `657e740204225a4852146a38e7a3b8859f422e22` — catalog source files/findings update.
- `5592bbcf989a5c70bdb6e0eed57d97a79804406b` — provenance ledger update.

Источник протокольного требования: Binance Spot API docs, https://github.com/binance/binance-spot-api-docs/blob/master/web-socket-streams.md


### 25.12.2026 — итоговый synthesis и приоритеты внедрения

Создан итоговый документ `knowledge_base/RESEARCH_SYNTHESIS_AND_ADOPTION_PRIORITIES.md`. Он сводит результаты глобального каталога, source-code audit, risk/data/analytics/storage research и новые документы knowledge base в целевую архитектуру, P0/P1/P2 приоритеты, лицензионные ограничения, список трёх изолированных прототипов и открытые engineering gates.

Главный итог: не импортировать монолитный торговый бот. Сохранить собственную модульную архитектуру с venue-specific data adapters, авторитетным OLTP ledger, независимым analytical store, центральным fail-closed risk gateway, атомарными общими резервами, durable order intent/reconciliation, paper execution и DEX-specific quote/fee controls. CEX остаются read-only; live signing/broadcast/execution не разрешены.

Документ также явно перечисляет, что исследование не доказывает: прибыльность стратегий, отсутствие уязвимостей в upstream проектах, корректность всех venue connectors, производительность Parquet на наших данных или готовность к live trading. Следующий этап — gap analysis против собственного canonical кода и benchmark, а не дальнейшее бесконечное расширение списка проектов.

Commits:
- `30a297f282de6de76ca7f1ed0d39eb64491beb99` — итоговый synthesis.
- `8366f8e1db2cb324a273ce9d3ac5315c3267639c` — ссылка из knowledge base index.



### 25.12.2026 — итоговая read-back и prototype verification

После создания synthesis выполнена повторная проверка GitHub:
- Branch head на момент проверки: `7b532974e9b0e2bb45ba8d3cbb333e817fb1e3a0`.
- Сравнение с `foundation/modular-bot`: ahead 50, behind 0; исследовательская ветка не расходится с базой и не слита.
- `catalog.json` успешно разобран как JSON: 13 структурированных записей.
- Из GitHub повторно прочитаны INDEX, synthesis, order-book integrity research, storage/replay research, catalog, prototype, test file и этот transcript; все файлы непустые, blob SHA получены.
- Прототип `order_book_integrity.py` и `test_order_book_integrity.py` скопированы в отдельный временный каталог и выполнены командой `python -m unittest -v`: **10/10 PASS**.
- GitHub Actions CI для research branch не запускался; это docs/prototype branch, локальные unit tests — единственная заявленная проверка нового прототипа.
- Независимая резервная копия research branch в GitLab/R2 не подтверждена. GitHub не считать единственной достаточной backup-копией.

No production merge, no dependency installation, no production DB/config/Railway/credentials/wallet changes and no live execution.


### 25.12.2026 — read-only gap analysis canonical implementation

Проведён source-level gap analysis канонической ветки `foundation/modular-bot`, HEAD на момент проверки `7f3bd1e2ee7af3b9585fd9c42fb181267efe221d`. Проверены risk.py / risk_policy / risk_runtime / risk_integration, paper controller/broker/ledger/reconciliation/valuation, portfolio.py, orderbook_stream.py + collector supervisor, market_data_quality.py, THORChain provider и соответствующие тесты/документы.

**Важно: ряд сильных защит уже реализован; не дублировать их как отсутствующие.**
- Fail-closed risk states NORMAL/DEFENSIVE/PROTECT/EMERGENCY/BLOCKED, numeric validation and unhealthy control gates.
- Risk decision audit persistence with read preflight; write failure downgrades to BLOCKED.
- Paper controller performs ledger reconciliation before risk evaluation; paper ledger fill/cash/position/event update is one DB transaction.
- Binance Spot stream already buffers before REST snapshot, bridges U/u sequence, ignores duplicates, rejects gaps, applies Decimal absolute quantities atomically, rejects crossed books, checks event freshness/future skew; collector discards local book and resynchronizes with exponential backoff.
- Market-data quality report binds the market observation to source/symbol/time/stream evidence.
- THORChain client is read-only and no signing/broadcast is present.

**P0 findings:**
1. No shared capital reservation across strategies; paper portfolios are keyed by strategy. `record_paper_fill` reads cash/position rows without visible explicit row lock or conditional atomic reservation. Risk audit and fill are separate transactions. Need PostgreSQL concurrency tests and shared portfolio/reservation primitives.
2. Risk event stores intent fingerprint, but storage-level `record_paper_fill` checks NORMAL state/event ID/key/strategy/allow flag without comparing fingerprint against exact fill. Add DB transaction-level recomputation and adversarial tests.

**P1 findings:**
3. Multi-currency accounting unsupported: portfolio loader only accepts USD, paper ledger holds one base-currency cash account and requires fill quote currency to equal it.
4. THORChain quote endpoint returns raw JSON; request validation does not strictly reject bool amount or validate streaming params, and response output/fees/min-out/expiry/route is not normalized into a typed risk object. Existing test file only covers 503 retry.
5. Paper engine is fixed-size/immediate-fill deterministic simulation; queue position, latency, partial fills, cancel uncertainty, market impact and THORChain pool movement not represented.
6. BTC source quality gate remains Binance-centric; no independent raw tick/L2 failover quorum.
7. Binance order-book sequence correctness is implemented, but reusable native sequence/checksum adapter contract for multiple venues remains incomplete.

**P2:** Arrow/Parquet benchmark not performed; risk profile caller-supplied daily-loss/exposure inputs need authoritative shared portfolio lineage/calibration; broaden strategy robustness matrix for no-lookahead, universe changes, missing data, warmup, holdout, multiple testing and stressed execution costs.

Created `knowledge_base/CANONICAL_IMPLEMENTATION_GAP_ANALYSIS.md`, indexed and cataloged. This is a read-only review; no canonical code, migration, DB, Railway, secrets, wallets or runtime settings changed. No CI run as no code was modified. No CEX execution or wallet signing/broadcast authorized.

Commit IDs:
- `9b078c3409d0987e0e3e0c05221547b1b728deab` — gap analysis document.
- `7964732b2d104dfe4c1c564ade08c69cf254fffa` — index.
- `c26f45dba7ae5d21a443ab59d5be7fea1703f355` — catalog.


### 25.12.2026 — GAP-002 fingerprint prototype and GAP-001 PostgreSQL reservation design

По команде пользователя продолжено аудит-исследование в изолированной ветке `research/knowledge-base-expansion`.

**GAP-002 — exact risk intent binding**
- Добавлен оригинальный reference model `prototypes/risk_intent_fingerprint.py`: canonical sorted JSON + SHA-256 over portfolio/strategy/venue/market/side/assets/Decimal quantity/limit price/max fee/fee asset/quote version.
- Добавлен тестовый файл `prototypes/test_risk_intent_fingerprint.py` с 12 adversarial/unit cases: Decimal canonicalization, partial/full fills, identity tampering, quantity cap, BUY/SELL limit direction, fee cap, changed intent, malformed/denied authorization, bool/NaN rejection and required fill ID.
- Добавлен `RISK_INTENT_FINGERPRINT_REFERENCE_MODEL.md` с явными ограничениями: in-memory prototype; digest не является authentication; production recomputation must happen inside fill transaction; cumulative multi-fill caps, DB locks and unique venue fill identity still required.
- Commit IDs: `af23101e76fe0c4b59808ad4a3ec313020768e00` (prototype), `2a32c20bf42ae945f9d00de5e5a232cf5fb48e92` (tests), `bc01d16ef7ad3a10335842ab1f8d3f3b9549a24f` (design doc), `4ef47bda496d6ec9adcf35975abdc44642de270b` (gap analysis), `734c6ee232583b15578e5e8bb592f5f26bf67005` (index), `1282fef2037a3aa25d6389402d253cbdfdef9e56` (catalog).
- **Tests have NOT been executed.** No pass status claimed; no local runtime or CI invoked.

**GAP-001 — PostgreSQL shared-capital reservation**
- Reviewed official PostgreSQL documentation for row-level locks, transaction isolation, serialization failures, unique constraints and ON CONFLICT semantics.
- Added `ATOMIC_SHARED_CAPITAL_RESERVATIONS.md`: initial design candidate uses shared portfolio row lock, deterministic subledger lock order, authoritative reread, conditional balance update, unique `(portfolio_id,intent_id)`, fingerprint verification in the same transaction, atomic consume/release and UNKNOWN reservation state for unresolved side effects.
- Added 10-case real-PostgreSQL concurrency test plan. No disposable PostgreSQL test was run; design-only.
- Commit IDs: `bb042d2422aa2c742a65bd7e3e4b2ddca995515a` (design), `45cdc2ca2fc5ae53365e058bb48beb98c699f3e6` (gap analysis), `ef581f43655f9499cf9d678ff1ea5e2a97fd753b` (index), `15f500128ffdb56f855eb5f65990663f69b087f4` (catalog).
- Catalog now has 16 records.

**Boundaries:** no canonical production code, DB schema/migration, Railway, secrets, wallets, live transaction signing/broadcast or CEX execution changed. AIH and AI Model Intelligence/Orchestration remain paused. Research branch remains isolated; no merge.


### 25.12.2026 — read-back verification and external backup status

Повторно прочитаны с GitHub research branch: transcript, оба новых GAP-002 prototype files, оба design documents, gap analysis, index and catalog. Все файлы доступны и непустые; catalog успешно разобран как JSON, содержит 16 records; записи GAP-001 и GAP-002 присутствуют. Transcript append подтверждён blob SHA `aad0e543fc4ae5e5d23fc771847a21d44bc99944` перед этой записью.

Сравнение `foundation/modular-bot...research/knowledge-base-expansion`: research branch **66 commits ahead, 0 behind**, merge base = canonical HEAD `7f3bd1e2ee7af3b9585fd9c42fb181267efe221d`. Ветка не слита.

GitLab backup **NOT CONFIRMED**. В текущем доступном наборе интеграций GitLab connector/action отсутствует; поиск доступных plugins по GitLab не вернул подходящего приложения. Поэтому нельзя заявлять, что текущий transcript или research branch уже попали в GitLab. Внешняя резервная копия остаётся pending; при появлении доступного GitLab пути необходимо включить именно актуальный `docs/CHAT_TRANSCRIPT.md` и проверить read-back/backup ID.


### 25.12.2026 — GAP-001/002 refinements, GAP-003/004, 27 local prototype tests

Continued research in research/knowledge-base-expansion. No canonical production changes.

**GAP-002:** Confirmed canonical PaperExecutionController already computes a fingerprint and risk_runtime persists it in the risk event. The missing control is comparison of persisted payload.intent_fingerprint to actual fill attributes in PaperBroker/storage. record_paper_fill verifies risk event ID/key, NORMAL state, strategy and allow flag but does not read/compare the fingerprint. Existing controller test for reusing a risk key with altered order tests risk-event idempotency, not the storage-boundary comparison. Updated reference model documentation accordingly.

**GAP-001:** Confirmed current record_paper_fill reads PaperPortfolio and PaperPosition without FOR UPDATE, computes new values in Python and writes absolute ORM values. Unique event_key only protects same-key replay. Distinct concurrent intents can plausibly cause lost updates/overspend under PostgreSQL Read Committed. This is a credible risk, not a reproduced exploit. Current portfolio is strategy-keyed; present concern is concurrent fills within one strategy; future shared portfolio widens risk. Added exact comparison to ATOMIC_SHARED_CAPITAL_RESERVATIONS.md. Local environment lacks psql/postgres, Docker/Podman, psycopg/psycopg2; outbound DNS unavailable. No PostgreSQL concurrency test run.

**GAP-003:** Added MULTI_CURRENCY_LEDGER_AND_VALUATION.md. Verified current paper configuration is USD-only, one cash balance and one quote currency per strategy portfolio, no currency field on positions, and USD-only valuation snapshots. QuantConnect LEAN CashBook docs used as design reference, no code copied.

**GAP-004:** Added THORCHAIN_QUOTE_VALIDATION_AND_ECONOMICS.md and read-only quote guard prototype. THORChain docs specify 1e8 units, 10-minute quote lifetime, 1 quote request/sec/IP, multiple fee components, recommended minimum/dust, liquidity_tolerance_bps, streaming quote values/times, halt/pause checks and no inbound address caching. Canonical client retries transient errors but returns raw quote JSON after minimal validation.

**Tests:** GAP-002 fingerprint 12/12; GAP-004 quote guard 15/15; combined local Python 3.13 harness 27/27 PASS. Qualification: network/DNS prevented repository clone; test harnesses reconstructed from fetched committed content, not byte-for-byte checkout and not CI. No DB concurrency tests.

**Commits from this work:** THORChain prototype 9fea130e6de1a2cd6937f90e0e5f1fcc08d6b46c; tests 98bfc02a549814e7f9c2621698413a1ce8585167; quote doc a0bd33bca0a19ea98d4515b617850ec79e159329; gap update 3972fe7ed096d9945577dcd0c01e6f5114e32f0a; index d760bf875ba0f8b8e0ab53e8262ebc378c9a3f02; catalog 6b7d39fe14b59403ca3fb40457cb4943947cc9cb; multi-currency doc 8ccee6d96158d8c6e84d83b959d547f85bdfaa04; gap update f9618e60524bba92d88c03e8392ab79fda2b1072; index cefd82f8f7ccdafebed991fd412e2840a1ebf0db; catalog 44512ecdceb84b4e8d25b078f44407f5a3c936db; atomic comparison doc 34b584406bf4178a75a969f1f834f467fc2f5662.

Catalog has 18 records. GitLab external backup remains NOT CONFIRMED. No canonical production code, DB schema/migration, Railway, secrets, wallets or live execution changed. AIH and AI Model Intelligence/Orchestration remain paused.


### 25.12.2026 — GAP-005/006/007; combined 49 local prototype tests

Continued source audit in research/knowledge-base-expansion; canonical branch untouched.

**GAP-005 paper simulation:** PaperBroker's estimated_slippage_bps is only a risk ceiling; simulated notional/fill uses reference_price (mock strategy uses last/mid). No side-aware ask/bid fill price, L2 consumption, partial fills, passive queue, latency distribution or cancel ambiguity. Separate market_liquidity analyzer is a REST snapshot-only indicator and explicitly excludes fees/latency/impact. Added PAPER_EXECUTION_SIMULATION_GAP_ANALYSIS.md plus Decimal depth-consuming marketable-order prototype and tests (12/12 local).

**GAP-006 source quorum:** canonical market_data_sources.py already implements SourceLineage, independent upstream quorum and tests; do not rewrite. But reviewed active PaperExecutionController/risk_runtime path does not call it. QuorumAssessment.eligible checks source count only, not price dispersion; duplicate source IDs use first input observation (order-dependent); MarketDataObservation accepts float prices. Added MULTI_SOURCE_MARKET_DATA_QUORUM_INTEGRATION.md and fail-closed wrapper tests (8/8 local).

**GAP-007 risk input provenance:** Risk policy has positive fail-closed checks, drawdown from equity curve, audit preflight/persistence downgrade, and controller ledger reconciliation. But daily_loss_pct and max_asset_exposure_pct are caller supplied through PaperRiskContext; they are not derived from an immutable current ledger/valuation snapshot. Equity history timestamps are ordered but not freshness-gated. RiskManager has no order-notional/reserved-exposure budget. EquityPoint stores float and drawdown converts money values to float; future authoritative snapshot must preserve Decimal. Added AUTHORITATIVE_RISK_INPUTS_AND_EXPOSURE.md.

**Prototypes:** marketable execution model now validates synchronized/stale/crossed/ordered levels, Decimal VWAP, partial fill, limit price, fee and adverse buffer. THORChain quote guard requires all three fee components and exact sum, normalizes request amounts, validates expiry/minimum/dust/slippage, and distinguishes top-level, fee and streaming slippage. THORChain test suite expanded to 17 cases.

**Combined local tests:** risk intent fingerprint 12/12; THORChain quote guard 17/17; paper execution 12/12; market-data quorum gate 8/8; total **49/49 PASS** under local Python 3.13. Qualification: outbound DNS prevented repository clone; harnesses were reconstructed from fetched committed source/test content. Not byte-for-byte checkout, not CI. No canonical test suite run, no PostgreSQL concurrency test.

**Research docs added:** PAPER_EXECUTION_SIMULATION_GAP_ANALYSIS.md; MULTI_SOURCE_MARKET_DATA_QUORUM_INTEGRATION.md; AUTHORITATIVE_RISK_INPUTS_AND_EXPOSURE.md; prototypes/paper_execution_model.py + tests; prototypes/market_data_quorum_gate.py + tests. Catalog now 21 records.

**Boundaries:** no production code, DB schema/migration, Railway, secrets, wallets or live execution changed. AIH and AI Model Intelligence/Orchestration remain paused. GitLab external backup remains NOT CONFIRMED.


### 25.12.2026 — GAP-008 and research branch boundary verification

Added CAPITAL_PROTECTION_SIGNAL_INTEGRATION.md. The canonical risk_snapshot module already calculates BTC short-window volatility/move, THORChain pool liquidity change, pool-vs-Binance oracle divergence, stablecoin depeg and keyword-triaged protocol news. Its aggregate snapshot intentionally keeps new_risk_allowed=false and execution_authorized=false. The reviewed PaperRiskContext/RiskRuntime path does not consume or persist this aggregate; these remain observability/manual-review inputs, not active risk gates. Several thresholds are uncalibrated; stablecoin reserve attestations are not checked; news is keyword triage. No production wiring.

Research branch read-only compare:
- branch head: 6881e390ae07434bfd3d5efc0082981ab1e9662f
- ahead of foundation/modular-bot: 119 commits
- behind: 0
- changed paths: 37, all under docs/ (no production source/config/test paths)
- GitHub Actions push workflow runs for latest research HEAD: none returned; no CI result claimed.
- Catalog: 22 records.
- GitLab backup: NOT CONFIRMED; no GitLab connector/tool currently available. External backup pending.

Local reconstructed prototype suite remains 49/49 PASS (Python 3.13); not byte-for-byte checkout and not CI. No PostgreSQL test. Research branch remains isolated; no merge. No canonical production code, DB schema/migration, Railway, secrets, wallets or live execution changed. AIH and AI Model Intelligence/Orchestration remain paused.


### 25.12.2026 — Проверка фактического сохранения переписки

По запросу пользователя проверено содержимое docs/CHAT_TRANSCRIPT.md непосредственно в GitHub, ветка research/knowledge-base-expansion.
- До этой записи файл имел blob SHA 0d16c856e0c5e65dbc5212825d408f3a49c0ba44 и размер около 405,954 символов; SHA совпадал с предыдущей проверкой, то есть после предыдущего контрольного сохранения файл фактически не менялся.
- Текущий HEAD ветки research/knowledge-base-expansion по списку GitHub branches: 22de1b3932b4a9302b6042d36dc7f9ce91f11ead. В конце прежнего текста транскрипта оставался более ранний снимок состояния (HEAD 6881e390ae07434bfd3d5efc0082981ab1e9662f), поэтому журнал отставал от актуального состояния ветки.
- Подтверждено: GitHub-копия транскрипта существует. Не подтверждено: автоматическое сохранение после каждых двух сообщений; фоновый механизм в этой сессии не настроен. Правило выполняется только фактическими обновлениями/коммитами, поэтому необходим контроль после двух новых сообщений и после важных этапов.
- GitLab: в доступных инструментах этой сессии GitLab-коннектор отсутствует; резервная копия переписки на GitLab НЕ ПОДТВЕРЖДЕНА и не должна считаться выполненной.
- Текущая проверка не меняла production-код, конфигурацию, БД, Railway, секреты, кошельки или торговое исполнение. Исследовательская ветка остаётся отдельной; слияние не выполнялось.


### 25.12.2026 — Введение двойного хранения журнала переписки

По запросу пользователя в папке docs/ настроено хранение двух файлов:
- docs/CHAT_TRANSCRIPT_PREVIOUS.md — полный предыдущий снимок журнала перед последним обновлением.
- docs/CHAT_TRANSCRIPT.md — текущий журнал, в который добавляются новые подтверждённые события.

Первый снимок CHAT_TRANSCRIPT_PREVIOUS.md создан копированием действующего CHAT_TRANSCRIPT.md целиком (407,340 символов; исходный blob SHA 4ab106c3e6ad051eaed75daa101f8176863b08cf). История в файлах не обрезалась. При каждом следующем обновлении сначала переносить текущий CHAT_TRANSCRIPT.md целиком в CHAT_TRANSCRIPT_PREVIOUS.md, затем обновлять CHAT_TRANSCRIPT.md; оба файла коммитить в ветку research/knowledge-base-expansion и проверять чтением/SHA. Файл PREVIOUS хранит ровно один предыдущий полный снимок; сам текущий журнал продолжает накапливать историю.

GitLab backup по-прежнему не подтверждён: доступного GitLab-инструмента в этой сессии нет. Никаких production-кода, конфигурации, БД, Railway, секретов, кошельков или торгового исполнения эти действия не меняли.


### 25.12.2026 — Продолжение аудита: GAP-009, привязка риск-авторизации к paper fill

Проверены непосредственно в GitHub на ветке research/knowledge-base-expansion исходники:
- src/bot/paper_controller.py, blob 30296f0fc84523a387e5c9ed79cd1627ecd71b9d;
- src/bot/risk_runtime.py, blob 4291375492486ca8845b574c73e6fa2d30923dcd;
- src/bot/paper_ledger.py, blob 3b3c6de77197afcefbdcb89f209d51cc66a969fb;
- src/bot/storage.py, blob 4041df2d5db7f4ea1afd2e987ab64d9941886c3b;
- tests/test_paper_controller.py, blob c061a32cbace4eee1192f8a073528672721e9175;
- tests/test_paper_ledger.py, blob 849d2ec81348b08c703e2231ba89e663ddddd438.

Подтверждён GAP-009 (P1 для целостности paper-учёта): контроллер формирует intent fingerprint и risk_runtime сохраняет его в риск-событии. Но paper_ledger не передаёт fingerprint в MarketStore.record_paper_fill. Storage проверяет risk event ID/key, NORMAL state, совпадение strategy_id и allow_new_simulated_entries, но не сравнивает fingerprint с фактическими asset/quote/side/quantity/price/fee/fill event key. Хэш payload ledger защищает повторное использование одного ledger event_key, но не связывает новое событие fill с точным авторизованным намерением. Прямой вызов storage для той же стратегии может связать другой fill с существующей NORMAL-авторизацией, если хватает виртуальных средств/позиции. Это не доказательство live trading уязвимости: рассмотренный paper controller не имеет exchange/signing/live-order path.

Ограничение проверки: вывод подтверждён инспекцией точного кода и тестов; отдельный исполняемый reproduction, PostgreSQL concurrency test и CI не запускались. Исправление не внедрялось.

Созданы/обновлены исследовательские документы:
- RISK_AUTHORIZATION_TO_LEDGER_BINDING_GAP.md;
- CANONICAL_IMPLEMENTATION_GAP_ANALYSIS.md (добавлен GAP-009);
- INDEX.md;
- catalog.json (23 records).

GitHub commits: new finding doc 8b4ab2e074e3cc2e29308ec989e867e05914c6e4; GAP analysis 6282047e077647bfb30eb3718803cd148eda33a1; index be818a0f7cc70fce1db318850afe235bb54e1096; catalog a7521e4f79e60a0914b4843227b0b4c0cdbf1997. Current transcript snapshot rotated into CHAT_TRANSCRIPT_PREVIOUS.md before this entry. No canonical production code, database schema/migration, Railway, secrets, wallets or live execution changed. GitLab backup remains unconfirmed.


### 25.12.2026 — Продолжение аудита: GAP-001, конкурентные paper fills

Повторно изучены в GitHub исходники и тесты research/knowledge-base-expansion:
- src/bot/storage.py, blob 4041df2d5db7f4ea1afd2e987ab64d9941886c3b;
- tests/test_paper_ledger.py, blob 849d2ec81348b08c703e2231ba89e663ddddd438;
- src/bot/paper_reconciliation.py, blob 42f58e9d540de221bda81ab94d35bff5c020e5f8.

Подтверждён на уровне исходников GAP-001: record_paper_fill читает PaperPortfolio и PaperPosition обычными SELECT/session.get без FOR UPDATE, затем проверяет cash/quantity в Python и записывает абсолютные значения, рассчитанные по незаблокированным данным. Движок не задаёт isolation_level; для PostgreSQL обычно действует Read Committed. Разные event_key не сериализуют разные fill операции.

Два реалистичных, но ещё не воспроизведённых сценария: (A) две покупки по 60 при cash=100 на разных активах обе читают 100 и обе записывают cash=40, хотя журнал фиксирует расходы 120; (B) две продажи по 0.75 при позиции 1 обе читают 1 и могут обе пройти проверку, в результате журнал продаёт 1.5 единицы. Это не утверждение о произошедшем инциденте: реальный PostgreSQL concurrency test не запускался.

Paper reconciliation является детектором: может отметить negative_rebuilt_cash, sell_exceeds_rebuilt_position и расхождение хранимого состояния с журналом; но не предотвращает гонку.

Официальная документация PostgreSQL перепроверена: Read Committed даёт statement-level snapshots; для consistency checks PostgreSQL рекомендует явные блокировки или Serializable с обработкой serialization failures. Ссылки: https://www.postgresql.org/docs/17/explicit-locking.html ; https://www.postgresql.org/docs/17/applevel-consistency.html ; https://www.postgresql.org/docs/17/transaction-iso.html

Создан CONCURRENT_PAPER_FILL_ACCOUNTING_GAP.md с точными исходниками, двумя сценариями, предлагаемым repair и 10-кейсовой матрицей PostgreSQL-тестов. Обновлены CANONICAL_IMPLEMENTATION_GAP_ANALYSIS.md, INDEX.md и catalog.json (24 records). Предложение: SELECT ... FOR UPDATE по portfolio row до чтения cash/position; все writers обязаны использовать тот же порядок блокировок. Для будущего shared capital — общий portfolio/account row, независимый от strategy.

GitHub commits: doc adbd4ee42dc9bb2cf50c78fdc0ab9222dbbb5b08; gap analysis ee1c5f902516d7e72f2f8e083b6cd6a05030065a; index ef45e0564e2917389ffe123ce8a439b1eb2a12b6; catalog c7e0e60e1efc4f721795ae27f0643af5b0488e0d. Transcript previous snapshot rotated before this entry. No production code, DB schema/migration, Railway, secrets, wallets or live execution changed. PostgreSQL reproduction, CI and GitLab backup remain unconfirmed.


### 25.12.2026 — Аудит конкурентных повторов и атомарности

Проверены exact GitHub source/test snapshots в research/knowledge-base-expansion:
- src/bot/storage.py blob 4041df2d5db7f4ea1afd2e987ab64d9941886c3b;
- src/bot/risk_runtime.py blob 4291375492486ca8845b574c73e6fa2d30923dcd;
- src/bot/paper_controller.py blob 30296f0fc84523a387e5c9ed79cd1627ecd71b9d;
- src/bot/paper_ledger.py blob 3b3c6de77197afcefbdcb89f209d51cc66a969fb;
- tests/test_paper_ledger.py blob 849d2ec81348b08c703e2231ba89e663ddddd438;
- tests/test_paper_controller.py blob c061a32cbace4eee1192f8a073528672721e9175.

Положительный результат: paper fill изменяет portfolio cash, position и добавляет PaperLedgerEvent в одной session.begin() транзакции. Ошибка до commit должна откатывать все изменения транзакции. Существующие тесты проверяют последовательный replay с теми же ключами, повтор после перезапуска SQLite и отклонение изменённого контекста/содержимого. Это не является доказательством конкурентной корректности PostgreSQL.

Новый GAP: risk audit и paper ledger используют SELECT-then-insert, после чего полагаются на уникальный event_key. При двух одновременных идентичных запросах оба могут не увидеть существующую запись; один вставит её, второй получит unique constraint / IntegrityError. Уникальность вместе с атомарной транзакцией должна предотвратить вторую зафиксированную запись и откатить изменения проигравшей транзакции, но проигравший запрос вернёт ошибку вместо уже существующего event ID. Для risk runtime ошибка приводит к BLOCKED; paper controller возвращает paper_ledger_write_failed. Это P2 reliability gap, не доказательство дублирования бухгалтерского эффекта.

Создан CONCURRENT_IDEMPOTENCY_REPLAY_GAP.md, обновлены INDEX.md и catalog.json (25 records). Рекомендация: сохранять уникальные ограничения; после ожидаемого конфликта ключа полностью откатить сессию, открыть новую транзакцию, повторно прочитать запись и вернуть ID только при точном совпадении canonical payload; иначе отклонить. Добавлена PostgreSQL test matrix для risk event, paper fill, portfolio open, same/different payload и commit ambiguity.

GitHub commits: doc bdaf80719c137793c3beed8e41e4ff25c394c51a; index 4b065bbb931441d0a8a6a52a8acccd805360b376; catalog ee20dd008fbb991553eb7b056260f160c833b03b. Transcript previous snapshot rotated before this entry. No production source/schema/migration/configuration, Railway, secrets, wallets or live execution changed. PostgreSQL concurrency reproduction and CI remain unperformed; GitLab backup remains unconfirmed.


### 25.12.2026 — GAP-010 внесён в сводный gap analysis

После отдельного аудита конкурентных idempotency retries новый finding зафиксирован как GAP-010 в CANONICAL_IMPLEMENTATION_GAP_ANALYSIS.md. Уточнение: уникальный event_key и единая DB-транзакция остаются защитными механизмами; same-key concurrent race может вызвать IntegrityError у проигравшего запроса, но для paper fill его транзакционные изменения должны откатиться. Это P2 reliability issue, не подтверждённое двойное списание/дублирование сделки. Repair — обработать только ожидаемый unique-key conflict: rollback, новая транзакция, re-read, точное сравнение canonical payload, вернуть существующий ID только при совпадении. Добавить PostgreSQL two-connection tests. GitHub commit: 52c90c680faaf0eda032fc44e590f1a830cc3d3e. No source/schema/migration change, no CI or PostgreSQL concurrency reproduction.


### 25.12.2026 — Продолжение GAP-006: market-data quorum comparability

Проведён полный обзор всех 60 Python-модулей src/bot/ research-ветки. Не найдено ни одного runtime import/call assess_independent_quorum, MarketDataObservation или QuorumAssessment за пределами определения самого market_data_sources.py. Функция используется отдельными unit tests только. Активный paper controller/risk_runtime принимает MarketDataQualityReport, привязанный к одной BTC observation и quality-checked Binance Spot BTCUSDT L2 sample; независимый multi-source quorum в risk gate не участвует.

В market_data_sources.py обнаружено дополнительное source-level ограничение: SourceLineage содержит instrument и market_type, но assess_independent_quorum не проверяет их однородность. После выбора по freshness и disjoint upstream roots функция вычисляет median по всем ценам. При передаче смешанных BTC/USD и BTC/USDT, spot и perpetual, либо разных base assets итоговая median не имеет сопоставимого смысла без явной нормализации. Также duplicate source_id обрабатывается через setdefault (first item wins), что зависит от порядка при конфликтующих ревизиях. QuorumAssessment.eligible проверяет только количество источников; dispersion threshold должен быть отдельной обязательной политикой.

Existing tests: проверяют lineage independence, stale/future exclusion, dispersion reporting и дублирование одного и того же object; не проверяют разные instrument/market_type, conflicting duplicate revisions или интеграцию в risk path.

Создан MARKET_DATA_QUORUM_COMPARABILITY_GAP.md. Обновлены MULTI_SOURCE_MARKET_DATA_QUORUM_INTEGRATION.md, INDEX.md, catalog.json (26 records). Рекомендации: canonical instrument/quote/market-type normalization; reject mixed instruments and spot/perpetual; deterministic duplicate resolution/rejection; Decimal/string price inputs; explicit max dispersion; bind full normalized set and policy version to risk event. Не подключать helper к execution authorization до этих исправлений.

GitHub commits: finding doc 04063bcb8b719afbf5aa2551ea89537f43d90f62; integration update 23777decaeb01c57ba1ffd69ed89bebfdd5e13c0; index 5a47061efb98e1b354fa6e5e99e959a33c30e2a3; catalog bc84da8098e4743cafd06d347a2fe16d30231917. No production source/schema/migration change, no CI or live market data test, no Railway/secret/wallet/live execution access.


### 25.12.2026 — GAP-009: повторная проверка авторитетности и свежести risk inputs

Повторно прочитаны текущие исходники research/knowledge-base-expansion и связанные тесты. Подтверждено: PaperRiskContext передаёт daily_loss_pct и max_asset_exposure_pct как caller-supplied значения; RiskRuntime проверяет числовой формат/диапазон через policy, но не получает snapshot ID, timestamp, valuation coverage или calculation version. calculate_equity_risk_report проверяет timezone-aware timestamps и строгий порядок, но не максимальный возраст последней точки.

Конкретное подтверждение: tests/test_risk_runtime.py helper equity_curve создаёт часовые точки начиная с 2026-12-01; test_runtime_persists_decision_and_returns_event_id ожидает NORMAL и разрешение новых simulated entries. На дату аудита 2026-12-25 такая кривая целиком устарела примерно на 22–24 дня, но freshness gate её не блокирует. Это подтверждает отсутствие проверки свежести в контракте, а не реальный live-инцидент.

Дополнительно: paper_valuation.value_paper_positions умеет fail-closed оценивать позиции по свежим котировкам и не выдавать complete NAV при неполном покрытии, однако активный PaperExecutionController не загружает persisted PaperEquitySnapshot/history и не сверяет ledger high-water mark; он передаёт в risk_runtime значения из PaperRiskContext. Значит, наличие отдельного безопасного valuation pipeline само по себе не делает его источником истины для risk gate.

RiskManager проверяет market age, bid/ask, spread и slippage; PaperBroker рассчитывает notional после проверок, но не ограничивает его отдельным max-order-notional и не сверяет с остатком портфельного/стратегического/asset exposure budget. Cash sufficiency в ledger не заменяет atomic exposure reservation (GAP-001). EquityPoint хранит float; authoritative ledger/risk snapshot должен оставаться Decimal/base-unit exact.

Обновлён AUTHORITATIVE_RISK_INPUTS_AND_EXPOSURE.md и дополнен GAP-009 в CANONICAL_IMPLEMENTATION_GAP_ANALYSIS.md. INDEX.md уже содержал ссылку на подробный документ; catalog.json уже содержал соответствующую запись, поэтому структура каталога не менялась. Источники и test blobs: paper_controller 30296f0fc84523a387e5c9ed79cd1627ecd71b9d; risk_runtime 4291375492486ca8845b574c73e6fa2d30923dcd; risk_integration 9387d89b41525841f92cc1f9fdfc9968d6aa2909; risk_policy 7ce6eab52b1af4aa52b0cbb9b15d310b9697f6fb; strategy_performance 2965ec6c64c81f5dbbba1d4cdfd8adf8729768a7; paper_valuation 3bd8fec90af52a871df12815a8f60dc72bf3d566; paper broker 67c6fb894dd3f8c893135e33aba05f8405df4a24; test_risk_runtime 11fea4a7ead47e120fb2429493eb85f712a7f7ca; test_risk_integration 2c8f8bbd25c5b58be076f5027027ee2767075e02; test_risk_policy 6be6c7d077796aa96c2c254168be183e45fe3788; test_strategy_performance a8683c13df436411b63447fe23009919e3a96518; test_paper_controller c061a32cbace4eee1192f8a073528672721e9175.

Source/test review only; tests not executed in this session; no PostgreSQL test. No production code, schema, CI, Railway, secrets, wallets or live execution changed. GitLab backup remains unconfirmed.


### 25.12.2026 — GAP-001: повторная проверка блокировок и точного transaction boundary

Повторно прочитаны текущие storage/paper исходники в research/knowledge-base-expansion. Подтверждено: PaperPortfolio имеет strategy_id как primary key и один cash_balance/base_currency; PaperPosition уникален по (strategy_id, asset); PaperLedgerEvent.event_key глобально уникален. В record_paper_fill транзакция есть, но portfolio загружается через session.get, позиция обычным SELECT; до Python-side checks и read/modify/write нет FOR UPDATE, conditional balance update или explicit Serializable. Два разных event_key поэтому не сериализуются одной только уникальностью журнала. Одновременное создание отсутствующей позиции также может столкнуться по unique (strategy_id, asset).

Уточнение риска: текущие портфели разделены по стратегиям, так что доказана проблема конкурентных операций внутри одного strategy account; общего shared multi-strategy account в текущей схеме ещё нет. Для будущего общего капитала нужен отдельный account/portfolio ID и общий lock/reservation row, независимый от strategy_id.

Controller выполняет reconcile до вызова ledger writer, но этот preflight не находится внутри той же транзакции и не защищает от параллельной записи. paper_ledger.py также читает портфель до record_paper_fill, однако авторитетная точка мутации — record_paper_fill.

Подготовлено уточнение в CONCURRENT_PAPER_FILL_ACCOUNTING_GAP.md и ATOMIC_SHARED_CAPITAL_RESERVATIONS.md. Для текущей схемы рекомендован кандидат: lock PaperPortfolio FOR UPDATE первым внутри транзакции; затем повторно читать позицию; lock order portfolio -> positions sorted by asset; в той же транзакции менять cash/position и добавлять append-only event. Все account mutators должны соблюдать единый протокол. Для будущего multi-strategy shared capital — отдельная account row. Duplicate event key: rollback, новый transaction, сравнить payload hash, вернуть прежний ID только при точном совпадении. 40001/40P01 — bounded whole-transaction retries; 23505 разбирать по constraint, не повторять слепо.

Добавлена PostgreSQL acceptance matrix: конкурирующие buys/sells, same/absent position, buy/sell, same/different event key, rollback fault injection, concurrent portfolio open и reconciliation after each case. Никаких утверждений о выполненном PostgreSQL тесте нет. Никаких production changes/migrations/CI/Railway/secrets/wallet/live execution не было. GitLab backup для актуальной переписки не подтверждён.


## 2026-12-25 — Завершение аудита: актуализация внешних проектов (этап 1)

Пользователь подтвердил порядок: окончательно закончить аудит/исследования торговых ботов и смежных компонентов, затем подготовить поэтапный план установки и испытаний на его Windows 10 ПК; до окончания исследования ничего не устанавливать и не менять в production.

Проверен текущий research branch `research/knowledge-base-expansion` по GitHub. Подтверждено наличие 26 записей в `knowledge_base/catalog.json`; INDEX содержит набор предметных исследований, прототипов и gap-анализов. `pyproject.toml`: Python >=3.11; базовые зависимости Pydantic, settings, PyYAML, httpx, structlog; dev — pytest/pytest-asyncio/ruff/mypy; api — Alembic, FastAPI, SQLAlchemy async, asyncpg, aiosqlite, websockets, PyJWT. Это первичная информация для будущего Windows/PostgreSQL test plan, не установка.

Проведена актуальная сверка официальных upstream-источников:
- Freqtrade 2026.10: release page сообщает об Order Book WebSocket support, decoupling RPC и удалении Python 3.11 support. Backtesting docs предупреждают о невоспроизводимости dynamic pairlists при использовании текущего состояния рынка; для повторяемости нужен фиксированный pairlist. Protections в backtest требуют явного --enable-protections. Ссылки: https://github.com/freqtrade/freqtrade/releases ; https://www.freqtrade.io/en/stable/backtesting/ ; https://www.freqtrade.io/en/stable/plugins/ .
- Hummingbot Strategy V2: официальные docs рекомендуют V2; Executors — конечные workflows (Position/DCA/Grid/TWAP/XEMM/LP), Scripts — прототипирование/простые стратегии, Controllers — долгоживущая оркестрация нескольких исполнителей; Gateway поддерживает AMM/DEX connectors. Arbitrage Executor одновременно работает с двумя legs, но это не atomic cross-venue execution; сохраняется leg risk. Ссылки: https://hummingbot.org/strategies/ ; https://hummingbot.org/strategies/v2-strategies/ ; https://hummingbot.org/strategies/v2-strategies/executors/arbitrage-executor/ ; https://hummingbot.org/connectors/ .
- THORChain docs: quote valid 10 minutes; inbound addresses не кэшировать; quote endpoint rate limit 1 req/sec/IP; запрашивать новый quote непосредственно перед дальнейшим действием; streaming swap default и меняет slip против времени/капитал-экспозиции. https://dev.thorchain.org/swap-guide/quickstart-guide.html .
- Uniswap API docs: refresh quote older than 30 sec before broadcast, use deadline; quote simulation не гарантирует on-chain success; cross-chain route может быть bridge/chained action, не single atomic swap. https://developers.uniswap.org/docs/trading/swapping-api/faqs ; https://developers.uniswap.org/docs/trading/swapping-api/concepts/swap-routing .

Создан документ `docs/research/open_source_bots/knowledge_base/UPSTREAM_REVALIDATION_2026-12-25.md`, добавлена ссылка в INDEX. Commit создания документа: 186d4a31d78803f5d2e1464dd1118ad0b9c855dd. Индекс обновлён отдельным коммитом; проверить SHA/содержимое после обновления.

Аудит пока НЕ объявлен завершённым. Открытые пункты: source-level pin/review актуальных Hummingbot V2 executor/controller paths и тестов; текущие Freqtrade orderbook websocket/backtest source paths; дополнительная DEX/AMM/LP lifecycle matrix; итоговая cross-project license/security/maintenance suitability matrix; финальная таблица adoption decisions. Полный upstream security audit не заявляется.

Никаких пакетов не устанавливали и не запускали; no production code/DB/schema/CI/deployment/secrets/wallet/live execution changes; Railway не использовался; GitLab backup актуального transcript не подтверждён.


## 2026-12-25 — Hummingbot V2 / LP recovery source audit

Продолжен этап закрытия аудита внешних торговых систем. Через GitHub API подтверждён Hummingbot master HEAD на 25.12.2026: commit `3351adad0a09f6a57a202219d3e52fe794672421` (18.11.2026). Ранее закреплённая ревизия совпадает с текущим master HEAD на момент проверки.

Выполнен source-level review выбранных Hummingbot V2 LP/DEX файлов и тестов:
- `lp_executor.py` blob `50935952453caafde86241d1759a2855452f63eb`;
- `gateway.py` blob `640a3f0891ee63c747f37ddff02960f749032166`;
- `lp_rebalancer.py` blob `645cc592cc40bdfd95e31d4336c522dd5cfb8103`;
- `test_recovery_paths.py` blob `421786f686af3dd080a7e609e4172d34f39aa18e`;
- `test_slippage_escalation.py` blob `5df024f670429681775ee734931cd3cf5bca08e0`;
- arbitrage executor tests blob `e2e24f8fe2edce8c22680a14bca83d628798349c`.

Подтверждённые положительные решения: LP open не повторяется, если позиция уже могла появиться on-chain; при потере метаданных executor пытается восстановить position address по списку позиций и bounds, но отказывается угадывать при неоднозначности; transient errors Gateway не приравнивает к отсутствию позиции; close retries используют fresh chain state, backoff и slippage escalation только при slippage-specific ошибке; при исчерпании попыток остаётся явный POSITION_HOLD и marker для ручного восстановления.

Выявлено ограничение: модели Gateway для AMM/CLMM pool price, fee_pct и token amounts используют float; последующий Decimal(str(value)) не восстанавливает исходную точность. Для нашей платформы обязательны Decimal/base-unit exact данные на границе парсинга. Также этот LP код относится к Gateway/Solana AMM/CLMM и не является реализацией THORChain BTC swap; disposition — REFERENCE ONLY / DESIGN PATTERNS CANDIDATE, не переносить код напрямую.

Добавлен раздел 5 в `UPSTREAM_REVALIDATION_2026-12-25.md`, документ commit `53fda67e0cd9619960180b92348e92aa195e0286`, blob `aab4e4f03b20e4402cd5c35f56ea8efbfb15001a`. Источники upstream зафиксированы в самом документе.

Тесты Hummingbot в этой работе не запускались; только прочитаны выбранные тестовые исходники. Никаких пакетов не устанавливали, chain/wallet не подключали, live trading не запускали; production/DB/schema/CI/Railway/secrets не менялись. GitLab backup актуального transcript не подтверждён.


## 2026-12-25 — Freqtrade 2026.10 source revalidation

Продолжен завершающий аудит актуальных upstream-компонентов. Через GitHub API найден tag Freqtrade `2026.10`, pinned commit `4cf0351e08d26e96a6429ef48103b726bb230cf8`.

Прочитаны исходники и тесты:
- `freqtrade/exchange/exchange_ws.py` blob `bff0fc585cbd6f5a762aa4c0fdaa6653466f04bf`;
- `freqtrade/exchange/exchange.py` blob `2225e5a708512aeb004e9d389bbf9712bd8e554e`;
- `freqtrade/freqtradebot.py` blob `1087e90854d4b3233e05f23c9b80098538626b57`;
- `freqtrade/strategy/strategy_wrapper.py` blob `dd4827ec8b486773b4a638e99db68f51d427dc6e`;
- `tests/exchange/test_exchange_ws.py` blob `9d00449614116aab7ba5048b348c5d72de3dc16a`;
- online compatibility tests blob `546c50e418a57a236eed76e0d2ceee877fb52926`.

Подтверждены полезные паттерны: WebSocket order book cache с per-pair freshness timestamp; snapshot copy на event-loop thread; timeout/cancel для зависшего snapshot; cleanup и REST fallback при отсутствии/устаревании WS. Однако inspected Freqtrade WS layer не содержит собственного explicit sequence-continuity/checksum gate; выбранные unit/online tests не показывают fault-injection gap/resnapshot assertions. Это не доказывает отсутствия venue-specific защиты внутри CCXT Pro, но означает, что Freqtrade слой сам такой гарантии не устанавливает. OrderBook type использует float price/amount tuples.

Подтверждена ранее выявленная небезопасная для нас sizing-семантика на tag 2026.10: `custom_stake_amount` обёрнут с `default_retval=stake_amount`; `strategy_safe_wrapper` возвращает default после callback exception. Для нашего risk gateway это REJECTED behavior — должен быть fail-closed.

Добавлен раздел 6 в `UPSTREAM_REVALIDATION_2026-12-25.md`, commit `9af95dffb3a78d829b07789d37ba748e5db0493f`, blob `23efa48afa288b6d9248822fa06a676f817e19c4`.

Тесты Freqtrade в этой работе не запускались; только source/test review. Не устанавливались пакеты, не подключались биржи, не использовались ключи/кошельки, не менялись production/DB/schema/CI/Railway. GitLab backup актуального transcript не подтверждён.


## 2026-12-25 — DEX aggregation, arbitrage and LP lifecycle research

Проведено исследование официальной документации 1inch, 0x Swap API, Uniswap, THORChain и Chainflip.

Ключевые результаты:
- 1inch: маршруты могут делиться между несколькими пулами/источниками; части исполняются по разным ценам, итоговая effective price — агрегированный результат. Не считать split route автоматически атомарным.
- 0x: staged flow indicative price -> allowance -> firm quote -> submit; quote несёт integer-string amounts, minBuyAmount, fees, balance/allowance issues и simulationIncomplete. Никогда не одобрять Settler; использовать только allowance target, явно возвращённый API. simulationIncomplete не доказывает ни успех, ни отказ.
- Uniswap: обновлять котировки старше 30 секунд перед broadcast, использовать deadline, валидировать transaction payload; simulation не гарантирует дальнейший on-chain успех. При bridge funding + swap важно атомарное выполнение в одной транзакции.
- THORChain: отдельные стадии inbound confirmation, observation/consensus, finality, outbound delay и outbound confirmation; возврат платит source-chain outbound fee; время от секунд до часов. Не считать inbound confirmation завершением.
- Chainflip: minimum accepted price и max oracle slippage; retry duration в блоках; DCA chunks могут иметь смешанный исход — ранние части успешно исполнены, оставшиеся возвращены. Каждая часть должна иметь отдельную запись.
- Uniswap v3/v4 LP: полный lifecycle mint/increase/decrease/collect/burn; выход цены за диапазон выключает fee accrual и меняет состав позиции, вплоть до one-sided inventory.

Создан документ `DEX_AGGREGATION_ARBITRAGE_AND_LP_LIFECYCLE.md`, commit `087baab10c681b78aa751fcf550186f455d367c8`; добавлен в INDEX (отдельный commit). Документ фиксирует архитектурные требования: protocol-specific state machine, no global quote TTL, no blind retries, immutable child legs/chunks, exact base-unit arithmetic, net arbitrage after all costs, separate LP principal/fees/inventory, manual unresolved recovery. Там же подготовлена 15-case paper test matrix (ещё не запускалась).

Источники: https://help.1inch.com/en/articles/16881469-understanding-partial-fills-and-split-routes-in-your-swap ; https://docs.0x.org/docs/introduction/quickstart/swap-tokens-with-0x-swap-api ; https://docs.0x.org/docs/introduction/api-issues ; https://developers.uniswap.org/docs/trading/swapping-api/start-building/integration-guide ; https://dev.thorchain.org/concepts/delays.html ; https://dev.thorchain.org/swap-guide/fees-and-wait-times.html ; https://docs.chainflip.io/protocol/swapping-basics ; https://docs.uniswap.org/docs/liquidity/overview .

Disposition: 1inch/0x/Uniswap/Chainflip — reference only; THORChain — protocol-specific adapter candidate; concentrated LP — future experimental module, not initial trading scope. Review based on official docs, not complete source/security audit. No package install, no SDK/test run, no wallets/keys/approvals/signing/broadcast, no production changes, no Railway spend. GitLab transcript backup not confirmed.


## 2026-12-25 — MEV, liquidity integrity and execution quality audit

Продолжено исследование MEV/sandwich, ликвидности и качества рыночных данных.

Проверены официальные источники:
- ethereum.org MEV: transaction ordering/inclusion/exclusion создают MEV; sandwich использует ожидаемое price impact сделки и ухудшает исполнение пользователя. https://ethereum.org/developers/docs/mev/
- Flashbots Protect: приватный mempool path скрывает транзакцию от public-mempool frontrunners/sandwich bots, доступны настройки приватности/скорости/возвратов. Это Ethereum-specific mitigation, не универсальная гарантия защиты от всех MEV/сетей/строителей. https://docs.flashbots.net/flashbots-protect/overview
- Binance Spot WebSocket: diff-depth с U/u sequence IDs; snapshot+buffered events должны собираться по venue rules; SBE depth 10ms, BBO SBE auto-culling под нагрузкой означает, что промежуточные устаревшие события могут быть отброшены. https://developers.binance.com/docs/binance-spot-api-docs/web-socket-streams ; https://github.com/binance/binance-spot-api-docs/blob/master/sbe-market-data-streams.md
- Uniswap: price impact зависит от размера сделки и pool liquidity, меняется с состоянием пула. https://support.uniswap.org/hc/en-us/articles/40074715860365-What-is-price-impact

Создан документ `MEV_LIQUIDITY_INTEGRITY_AND_EXECUTION_QUALITY.md`, commit `0f4f46c2329f113f5656b39e8e3ea442b2c6476a`; добавлен в INDEX (отдельный commit). Документ фиксирует требования: private routing не считать гарантией и не делать fallback на public RPC незаметно; строить DEX price-impact curve по размерам; CEX BBO/snapshot/diff/trades не смешивать; book sequence gaps инвалидируют книгу до resnapshot; хранить event/receive/process timestamps; manipulation signals (cancel intensity, order lifetime, persistence, trade-to-book, refill, pool churn) вероятностные, не доказательство spoofing; реалистичный paper simulator учитывает latency, adverse price move, partial fills, refunds, capital lock, fees/gas.

Добавлена 15-case paper test matrix (не запускалась). CEX остаётся read-only, никаких ордеров CEX не размещаем. Flashbots/MEV — только reference/design candidate; live transaction signing/broadcast не разрешены.

Никакие пакеты/тесты не запускались, exchange accounts/RPC/wallets/keys не подключались, транзакции не подписывались и не отправлялись. Production/DB/schema/CI/Railway не менялись. GitLab backup актуального transcript не подтверждён.


## 2026-12-25 — Historical replay and execution simulation audit

Продолжено исследование достоверности backtest/paper execution.

Проверены актуальные официальные docs:
- NautilusTrader data/venues: L3 > L2 > L1 > trades > bars по детализации; bars не показывают intrabar order, spread, depth или queue; даже историческая книга не моделирует влияние гипотетического ордера на рынок. https://nautilustrader.io/docs/latest/concepts/backtesting/data-and-venues/
- NautilusTrader fill models: L2/L3 walk levels; L1 требует slippage assumptions; permissive defaults могут считать touched limit fill eligible с probability 1 и slippage 0; historical book immutable, без liquidity_consumption одинаковая displayed depth может быть использована несколькими simulated orders. https://nautilustrader.io/docs/latest/concepts/backtesting/fill-models/ ; https://nautilustrader.io/docs/latest/concepts/backtesting/fill-prices-and-matching/
- HftBacktest: отдельно моделирует feed latency, order-entry latency, order-response latency и queue; но replay не изменяет исторический рынок и не учитывает market impact, некоторые partial-fill cases нереалистичны. Accelerated mode может отключать queue estimation, order-response latency и partial fills. https://hft.readthedocs.io/en/latest/latency_models.html ; https://hft.readthedocs.io/en/latest/order_fill.html ; https://hftbacktest.readthedocs.io/en/latest/tutorials/Accelerated%20Backtesting.html
- Freqtrade candle backtesting assumptions: ордера могут считаться исполненными по requested price при нахождении цены в high/low свечи, без slippage. https://www.freqtrade.io/en/stable/backtesting/ (документированная логика также сверена с source docs).

Создан документ `HISTORICAL_REPLAY_AND_EXECUTION_SIMULATION_AUDIT.md`, commit `d33e1b65d9bfaf43022de75317c6b35361ff8162`; добавлен в INDEX (отдельный commit). Документ определяет multi-fidelity ladder: A OHLCV — signal hypothesis; B trades+L1 — spread screening; C L2+event replay — depth/partial-fill estimate; D L3+latency+queue — advanced estimate; E forward shadow без ордеров; F small live pilot — только после отдельного разрешения и security gates. Также добавлены 16 acceptance tests (не запускались).

Ключевой проектный вывод: исторический replay сам по себе не доказывает market impact; не допускать повторного использования одной глубины разными paper-стратегиями; фиксировать fill model/version/seed/data manifest; default fills/slippage должны быть явно ужесточены. NautilusTrader — design reference/candidate; HftBacktest — reference only из-за отсутствия market-impact modeling; Freqtrade — bar screening only для execution-sensitive задач.

Никаких установок/тестов/подключений аккаунтов/ключей/кошельков/ордеров не было. Production/DB/schema/CI/Railway не менялись. GitLab backup актуального transcript не подтверждён.


## 2026-12-25 — Security and software-supply-chain audit

- Continued the planned pre-installation audit in `research/knowledge-base-expansion`; no production branch or Railway resources changed.
- Inspected exact project files at the research branch: `pyproject.toml` (blob `0a9f0349f6a954afb0aa213e46ba6181ac5df3f2`), `Dockerfile` (blob `b9c1cf28285a365f0fb874331e26f90856bc0ee9`), `docker-compose.yml` (blob `8ac755a3c6c2ebd282b54380403169fa1a132a65`), `.gitignore` (blob `691d39017a45854ee1d140261f941c4d81397e9a`), and `src/bot/api.py` (blob `1d385c73add72707f67b3d5395b858b1d28238a4`).
- Identified reproducibility risks: dependency declarations are broad lower bounds; no lockfiles were found at the checked root paths; Docker installs from an unlocked resolver; Python and PostgreSQL images use mutable tags.
- Identified deployment-hardening items: Compose publishes API as `8000:8000`; admin endpoints require a strong Bearer token (>=32 chars) but the API also intentionally exposes public read-only status/market/protection routes; no `.dockerignore` was found at the checked root path. These are configuration/security boundaries to harden, not proof of an exploitable vulnerability.
- Confirmed Hummingbot Gateway handles wallet private keys and fund-moving endpoints; exclude it from the public analytics service. NautilusTrader's release/dependency controls provide a useful benchmark. Freqtrade source is GPL-3.0-only and remains design reference only pending legal review.
- Researched OWASP secret handling, SSRF, unsafe deserialization; pip hash-checked installs; GitHub workflow dependency lockfiles, dependency review and artifact attestations.
- Created `docs/research/open_source_bots/knowledge_base/SECURITY_AND_SUPPLY_CHAIN_AUDIT_2026-12-25.md`, commit `19e1e85b414cfef5ce6d50fa476a673f31ba3bde`; indexed it in `INDEX.md`.
- No dependency resolver, package installation, image build/scan, runtime test, penetration test or dynamic analysis was performed. No third-party code was copied; no production source/config/schema/CI/Railway/wallet/exchange execution path was changed.
- Next: verify current license files and dependency trees for shortlisted candidates; then research historical market-data providers, archival depth coverage, API limits, retention and redistribution rights before planning the local Windows/PostgreSQL test stand.


## 2026-12-25 — Historical market-data providers and usage rights

- Continued provider research after the security/supply-chain audit. No paid subscription, account signup, API key, data download or integration was used.
- Compared Binance public archives/API, THORChain Midgard/THORNode, CoinMarketCap API, Coin Metrics Community, CoinAPI and Kaiko using official documentation and current provider pages.
- Key findings: Binance public archives are a no-subscription starting point for candles and trades but do not provide the historical L2 evidence required for high-fidelity queue/depth replay; THORChain Midgard is suitable for indexed time-series analytics while THORNode remains the protocol-critical source; Coin Metrics Community is non-commercial; CoinMarketCap commercial API plans have restrictions on standalone redistribution and user/product scope; CoinAPI's current pricing page advertises full L2 at about $500/month; Kaiko uses custom enterprise quotes.
- Recommended staged path: use official free archives for candles/trades, capture and validate our own forward L2 snapshots/diffs for a small liquid universe, and only price a narrow historical-L2 pilot if a measured need justifies it.
- Created `docs/research/open_source_bots/knowledge_base/HISTORICAL_MARKET_DATA_PROVIDERS_AND_RIGHTS.md`, commit `5691da3f91e53b2f8fab17a48bb3547018d75d79`; indexed it in `INDEX.md`.
- This is provider documentation research, not a legal opinion. Exact terms, redistribution/display rights, coverage, price and rate limits must be confirmed against the contract before commercial use.
- No production code, schema, CI, Railway, CEX order path, wallet or live transaction path was changed.
- Next: consolidate license eligibility and data-source selection into a short-list matrix, then finish the local Windows/PostgreSQL test-stand plan only after security and provider research is complete.


## 2026-12-25 — Component adoption shortlist

- Consolidated source/license/security and market-data-provider research into a conservative adoption matrix for the multi-asset platform.
- Preferred near-term path: keep the current modular Python platform; use official Binance read-only market-data endpoints/archive, THORChain Midgard for analytics and THORNode for protocol-critical state; capture our own forward L2 evidence for a small liquid symbol universe.
- Optional later candidates: CCXT read-only normalization, CoinMarketCap commercial API after terms review, skfolio/Riskfolio-Lib/PyPortfolioOpt for offline research, Arrow/Parquet for analytical history after benchmarks.
- Design references only for now: NautilusTrader, Hummingbot core, HftBacktest, Freqtrade. Hummingbot Gateway is excluded from the public analytics process because it handles wallet keys and fund-moving endpoints. GPL/custom/proprietary components remain blocked from code reuse pending exact legal review.
- Deferred: CoinAPI/Kaiko historical depth subscriptions until measurable need and written commercial terms justify cost; no package installation or integration authorized by this shortlist.
- Created `docs/research/open_source_bots/knowledge_base/COMPONENT_ADOPTION_SHORTLIST.md`, commit `2cab3cc58c8a86f59ea02e5ada45ac5086a250f1`; indexed it in `INDEX.md`.
- Updated transcript under the two-file rotation rule: first copied the complete prior `CHAT_TRANSCRIPT.md` into `CHAT_TRANSCRIPT_PREVIOUS.md`, then appended this confirmed milestone to current transcript.
- Next: prepare the local Windows 10 + PostgreSQL test-stand plan (no installation yet), including resource limits and a safe workflow that does not alter the secondary Windows SSD.


## 2026-12-25 — Local Windows/PostgreSQL test-stand plan

- Researched official PostgreSQL/EDB Windows installation guidance, Docker Desktop/WSL2 prerequisites, PostgreSQL resource settings and Windows 10 lifecycle.
- Recommended first option: native PostgreSQL 16 Windows installer, matching the project's current PostgreSQL 16 Compose major version; avoid Docker Desktop/WSL for the first DB-only test unless native installation proves incompatible.
- Important new security constraint: Windows 10 Home/Pro normal support ended 14 Oct 2025. Consumer ESU can provide updates through 12 Oct 2027 for enrolled eligible devices. Before any internet-connected dev environment, confirm ESU/update status; no public/LAN exposure or secrets on an unpatched host.
- Plan protects the secondary WD Blue SSD containing another Windows installation; no formatting, partitioning, mounting, boot changes or install there.
- Drafted localhost-only PostgreSQL test database/role, manual service startup, conservative resource use, dependency-lock gate, synthetic fixtures, backups and 12 PostgreSQL concurrency/rollback/idempotency acceptance cases.
- Created `docs/research/open_source_bots/knowledge_base/WINDOWS_POSTGRESQL_TEST_STAND_PLAN.md`, commit `b6d54510af1a3cad84d7125466f02cadf338db52`; indexed it in `INDEX.md`.
- **No installation was performed.** No PostgreSQL/Python/Docker/WSL packages installed; no Windows features/services/config changed; no database created; no tests run; no secondary disk accessed.
- Before any install, need the exact `winver` version/build, Windows ESU/security-update status, active system disk/free space and confirmation of no existing PostgreSQL port conflict; installation requires explicit user approval.


## 2026-12-25 — Correction: dedicated WD Blue test SSD

- User clarified the hardware layout: the test environment is the separate WD Blue SSD, which already has its own genuinely activated Windows 10 Pro x64 installation and about 200 GB free.
- The primary SSD containing personal data must not be used for this project/test environment.
- Corrected `WINDOWS_POSTGRESQL_TEST_STAND_PLAN.md`: use/boot the existing WD Blue Windows installation; do not format, repartition or reinstall it; place repository, Python environment, PostgreSQL binaries/data, fixtures and test backups on WD Blue only; positively identify its disk and actual drive letter before writes; keep the primary personal-data SSD completely out of the workflow.
- No disk was accessed or modified, no installation performed, and no data was moved. This is a plan correction based on the user's clarification.


## 2026-12-25 — Промежуточная фиксация прогресса и пауза подготовки

- По просьбе пользователя зафиксировано текущее состояние проекта; дальнейшую подготовку тестового стенда отложить до отдельного сигнала пользователя.
- Каноническая рабочая ветка проекта остаётся `foundation/modular-bot` (базовый commit при сравнении: `7f3bd1e2ee7af3b9585fd9c42fb181267efe221d`). Исследовательская ветка: `research/knowledge-base-expansion`; проверенный HEAD до этой записи: `d4e19da3d465dde582aced78acefec4694a52fb7`. Сравнение на момент проверки: 198 commits ahead, 0 behind. Изменения относительно canonical branch находятся только в `docs/`; production-код не переносился и research branch не объединялась.
- Сохранены исследования и документы по архитектуре торговой/аналитической платформы, атомарным резервам капитала, рисковым ограничениям, ledger integrity, market-data quorum, order-book integrity, DEX aggregation/LP lifecycle, MEV, историческому replay, security/supply chain, лицензиям и правам на данные, выбору компонентов и источников данных. Прототипы risk budget, reconciliation guard, order-book integrity и THORChain quote guard имеют только локальные результаты тестов, отражённые в документах; это не PostgreSQL integration/production acceptance.
- Основные незакрытые инженерные gaps сохранены: атомарные блокировки/резервы общего капитала; связывание risk authorization с точными ledger fill fields; multi-currency ledger/FX; THORChain quote normalization/expiry; реалистичность paper execution и liquidity consumption; фактическое включение quorum в активный risk path; authoritative/fresh risk inputs и exposure limits; конкурентная idempotency/replay. PostgreSQL concurrency acceptance matrix подготовлена как план, но PostgreSQL-тесты не запускались.
- Security/provider research: не устанавливались зависимости, не создавались API keys/accounts, не подключались кошельки и биржевые аккаунты, не отправлялись ордера/транзакции. CEX остаются read-only. THORChain/DEX live execution и signing/broadcast не разрешены.
- Railway: не запускался и не использовался для текущих исследований; расходы/кредиты не увеличивались этими действиями. GitLab backup актуального transcript на момент фиксации не подтверждён; не утверждать, что внешний backup выполнен. Cloudflare R2 также не подтверждён.
- Тестовый компьютер: отдельный WD Blue SSD с уже установленной активированной Windows 10 Pro x64 и ориентировочно 200 GB свободного места. Это целевой тестовый диск; основной SSD с личными данными полностью исключён. WD Blue не форматировать, не переразмечать и не переустанавливать Windows. Проект, Python venv, PostgreSQL, тестовые данные и локальные backups в будущем размещать только на WD Blue после идентификации диска/буквы и проверки Windows build/ESU/портов.
- `WINDOWS_POSTGRESQL_TEST_STAND_PLAN.md` проверен на research HEAD: blob `9bac7d289436f88f5f32d372000de0babc7bdc4e`; в нём корректно указано использовать существующую Windows на WD Blue и исключить primary personal-data SSD. План остаётся планом, установки и настройки не выполнялись.
- Непосредственно сейчас: только зафиксировать документацию и transcript. Не начинать подготовку Windows, установку PostgreSQL/Python/Docker/WSL, не менять диски/службы/порты, не создавать базы и не запускать тесты до нового явного запроса пользователя.
- Transcript rotation выполнена по правилу: полный прежний `CHAT_TRANSCRIPT.md` скопирован в `CHAT_TRANSCRIPT_PREVIOUS.md`, затем текущая версия пополнена этой записью. После commit проверить оба blob SHA, длину/хвост файлов и итоговый branch HEAD.


### Verification record — 2026-12-25

- Transcript rotation commit: `d97c2b16006e5e6f76a5e3b3f113a3524a3e96b4`; follow-up transcript commit: `11b3e487b52c941f6037e4eeb324487bdd26bd2f`.
- At the first verification, current transcript blob was `fe40e8c267984575e9f484368b9f24e1fa056c49` (453,228 characters); previous snapshot blob was `d22395b2593a0cffedbcbdd8ae9dd611008c84ac` (449,665 characters). Current transcript contained the pause entry; previous ended at the prior WD Blue correction.
- Research branch HEAD at that verification: `11b3e487b52c941f6037e4eeb324487bdd26bd2f`; compare to `foundation/modular-bot`: 200 ahead, 0 behind, 50 changed files, zero changed paths outside `docs/`.
- WD Blue test plan blob verified as `9bac7d289436f88f5f32d372000de0babc7bdc4e`; wording correctly identifies WD Blue as the designated test disk and excludes the primary personal-data SSD.
- GitLab backup remains unverified/not performed in this session. No Windows preparation, installations, disk operations, database creation or tests were started.


---

## 2026-12-25 — Утверждение способа удалённой работы с Windows

Пользователь рассмотрел альтернативу: установить Android-версию ChatGPT в BlueStacks на Windows, чтобы обойтись без телефона и получить изолированную среду. После сравнения вариантов утверждён основной путь: официальный ChatGPT Desktop на Windows 10 с Computer Use; при наличии доступа в аккаунте — официальный Remote Connections для подключения мобильного приложения ChatGPT как пульта управления.

Решение и причины:
- ChatGPT Desktop предпочтительнее BlueStacks для работы с Windows GUI, файлами проекта, Python и PostgreSQL.
- BlueStacks/Android ChatGPT не даёт полноценного управления Windows и добавляет ненужный слой эмуляции и расход ресурсов.
- Телефон не обязателен для всей работы; он используется как удалённый интерфейс/пульт при доступности Remote.
- Сначала проверить доступность Computer Use и Remote для аккаунта и актуальность официального Windows-приложения.
- Computer Use работает с видимым передним планом; не считать его фоновым администратором Windows. Он не должен обходить UAC или самостоятельно подтверждать системные административные запросы.
- Не отключать UAC, не передавать пароли и не создавать постоянный неограниченный административный доступ.
- Административные установки и потенциально опасные изменения — только после явного подтверждения пользователя.
- Целевой стенд — только отдельный WD Blue SSD с существующей Windows 10 Pro x64. Не форматировать диск, не переразмечать, не переустанавливать Windows; основной SSD с личными данными полностью исключён.
- BlueStacks не устанавливать.
- Подготовка Windows, установка ChatGPT Desktop, Python/PostgreSQL и любые изменения системы пока НЕ начаты и остаются приостановленными до отдельной команды пользователя.
- Реальные сделки/транзакции остаются запрещены без отдельного явного разрешения.


## 2026-12-25 — Утверждение отдельного направления Multi-Asset Arbitrage Research

### Пользователь
Пользователь предложил исследовать безналичный криптоарбитраж вместо наличной схемы из новости ЦБ: пары монета/стейблкоин и обратные обмены, а также схемы без стейблкоинов (монета A → монета B → монета A), треугольные маршруты и межплощадочные расхождения. Отдельно уточнил, что нативный BTC слишком медленный для частых DEX-циклов, поэтому для смарт-контрактных сетей следует исследовать обёрнутые/токенизированные представления BTC как отдельные активы. Подчеркнул необходимость быстрых, актуальных и проверенных данных и безопасного исполнения, иначе возникает риск потерь. Попросил обобщить всё как отдельный модуль/направление в исследовательской ветке и сохранить на будущее.

### Ассистент — утверждённая концепция
Создаётся отдельное направление **Multi-Asset Arbitrage Research** в knowledge base исследовательской ветки. Оно охватывает:
- stablecoin-quoted spot arbitrage (например, SOL/USDC, ETH/USDC);
- non-stablecoin pair round trips (A → B → A, например SOL/ETH), с измерением результата в исходном активе и независимой расчётной валюте;
- triangular/multi-hop arbitrage (например USDC → SOL → ETH → USDC);
- cross-DEX/cross-venue сравнение;
- cross-chain возможности как отдельный более рискованный класс с учётом мостов, задержек, финальности и риска неполного завершения.

Важное уточнение: простая последовательность A → B → A сама по себе не является арбитражем. Она должна вернуть больше исходного актива после всех комиссий и издержек либо быть отдельно определённой относительной стратегией с контролируемой инвентарной экспозицией.

### Активы и сети
- Нативный BTC в Bitcoin L1 не использовать для частых быстрых DEX-циклов, где каждый раз требуется межсетевой перевод. Сохранять его как отдельный актив хранения/оценки и источник рыночных данных.
- Для смарт-контрактных DEX исследовать токенизированные BTC-представления (WBTC, cbBTC, tBTC; другие — только после отдельной проверки). Не считать их взаимозаменяемыми с BTC или друг с другом: проверять сеть и адрес контракта, эмитента/кастодиальную модель, обеспечение и погашение, freeze/blacklist полномочия, мосты, ликвидность, depeg и доступность по юрисдикции.
- Первоначальные кандидаты для исследования: Solana (SOL/USDC, SOL/USDT, ликвидные SOL-пары), Base (ETH/USDC), Arbitrum (ETH/USDC), Ethereum (WETH и проверенные BTC-представления), TRON (экономика USDT-переводов и доступные рынки), THORChain (отдельная модель нативных межсетевых свопов с входящими/исходящими комиссиями, quote expiry, confirmation/refund states). Это исследовательский список, а не утверждение текущей доходности или юридической доступности.

### Данные, скорость и целостность
Обязательные требования:
- WebSocket-потоки там, где доступны: стаканы, сделки, pool state/reserves и статусы площадок; REST — для начальных snapshot, восстановления, route discovery и независимой проверки.
- Хранить exchange timestamp, local receive timestamp, источник, sequence/version, идентификатор рынка/пула и ссылку на raw evidence.
- Проверять последовательности и checksum стаканов; при пропуске, stale data, mismatch или malformed update инвалидировать книгу и выполнять resnapshot.
- Сравнивать действительно независимые источники; не считать агрегаторы, питающиеся одним и тем же пулом, независимым подтверждением.
- Получать исполнимые DEX quotes на точный размер сделки; отличать indicative price, quote, simulation и confirmed execution.
- Fail closed: устаревшие, отсутствующие, противоречивые или непроверенные данные блокируют сигнал/исполнение.
- Измерять data latency, quote age/expiry, decision latency, execution latency и clock drift.

### Экономика маршрута
Для каждого размера рассчитывать фактический input/output, глубину, price impact, slippage, swap/trading fees, gas/network/priority fees, aggregator/protocol charges, bridge/deposit/withdrawal/rebalancing costs, expected completion time, partial/failure risk, capital utilization и opportunity cost. Показывать gross spread, net P&L в исходной монете и отдельно P&L в независимой расчётной валюте. Для балансов, fills, комиссий и P&L использовать exact decimal/fixed-point, не binary float.

### Будущая безопасность исполнения
- Приоритет раннего исследования — same-chain маршруты и заранее размещённая инвентаризация, но с явным учётом рисков распределённого капитала, площадки и ребалансировки.
- Для маршрута нужна state machine: prepared → revalidated → submitted → partial/confirmed → completed/failed/expired/recovery-required.
- Две независимые swap-операции не считать атомарными; моделировать исполнение первой ноги и отказ второй.
- До любого будущего исполнения требуются свежая перепроверка котировки, точный risk authorization digest, лимиты ордера/экспозиции/убытка, idempotency и сверка состояния.
- При stale feed, sequence gap, disconnect, unknown submission outcome, неожиданном fill или reconciliation mismatch — остановка новых маршрутов и безопасное восстановление.
- CEX остаётся read-only; signing/broadcast и live execution не разрешены без отдельного явного разрешения пользователя.
- Исключить наличные циклы, третьи банковские переводы, обход AML/KYC и сокрытие происхождения средств.

### Метрики и этапы проверки
Логировать все найденные, пропущенные и отклонённые сигналы: freshness, sequence/checksum, source dispersion, quote age, latency, expected vs actual output, slippage, fill/partial/failure rates, fees, liquidity consumed, inventory utilization, net P&L и версии моделей/данных. Этапы: проверка активов/контрактов → read-only capture → data-quality tests → offline replay → calibration fees/liquidity → forward shadow → paper execution → legal/security review → только затем возможное обсуждение ограниченного live pilot с отдельным разрешением.

### Фактически выполнено в этой фиксации
- Подготовлен отдельный документ `docs/research/open_source_bots/knowledge_base/ARBITRAGE_RESEARCH_MODULE.md`.
- Документ добавлен в knowledge-base INDEX.
- Выполняется ротация двух transcript-файлов: предыдущий полный `CHAT_TRANSCRIPT.md` копируется в `CHAT_TRANSCRIPT_PREVIOUS.md`, затем текущая версия пополняется этим подтверждённым решением и статусом записи.
- Все изменения остаются только в `research/knowledge-base-expansion`; canonical `foundation/modular-bot` не меняется и merge не выполняется.
- Это документация и исследовательская постановка задачи: сканер, WebSocket ingestion, API adapters, wallets, keys, orders, transactions, paper execution и live execution не создавались и не запускались.
- GitLab backup актуального transcript не подтверждён и не заявляется.

### Следующие исследовательские приоритеты
1. Same-chain two-leg и triangular маршруты Solana.
2. Сравнение Base и Arbitrum с учётом gas, ликвидности и исполнимых котировок.
3. Cross-DEX сравнение quote/depth и integrity.
4. Отдельная проверка WBTC/cbBTC/tBTC: контракты, эмитенты, обеспечение, freeze/redeem, мосты и ликвидность.
5. THORChain economics как отдельный межсетевой маршрут.
6. Межсетевые мосты и ребалансировка — после измерения same-chain методов.
