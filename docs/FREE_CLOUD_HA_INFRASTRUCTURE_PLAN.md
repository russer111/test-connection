# Бесплатная облачная инфраструктура и независимый резервный контур

**Дата исследования:** 2026-12-23  
**Проект:** THORCHAIN BTC ACCUMULATOR  
**Репозиторий:** russer111/test-connection  
**Рабочая ветка:** feature/btc-paper-valuation-history  
**Статус:** архитектурное решение для подготовки; облачные аккаунты и ресурсы ещё не создавались.

## 1. Цель и ограничения

Цель — получить максимально устойчивую круглосуточную инфраструктуру для внутреннего торгового ядра, сборщиков рыночных данных, shadow signals, Paper Trading, журнала и мониторинга при нулевых обязательных ежемесячных расходах.

Нельзя обещать «бесплатно навсегда» или гарантированную доступность: провайдеры могут менять free-tier, ограничивать capacity, отзывать ресурсы, требовать платёжный метод для проверки личности или тарифицировать превышение лимитов.

Запрещено искусственно расходовать CPU/RAM/трафик, подделывать активность или пытаться обходить правила idle reclamation. Keep-alive применяется только там, где он соответствует документированной модели сна, и предпочтительно совмещается с реальной полезной работой приложения.

Торговый процесс должен переживать рестарты и потерю узла за счёт персистентного состояния, идемпотентных задач, журналирования и проверенного восстановления. «Не засыпать» не заменяет отказоустойчивость.

## 2. Результат сравнения

### Oracle Cloud Infrastructure — основной кандидат

Официальные Always Free ресурсы в home region:

- Ampere A1 Arm compute: совокупно до 1,500 OCPU-hours и 9,000 GB-hours в месяц — эквивалент 2 OCPU и 12 GB RAM при непрерывной работе;
- до 200 GB Block Volume суммарно, включая boot volumes;
- до двух AMD E2.1.Micro VM с 1/8 OCPU и 1 GB RAM каждая, в пределах общего распределения бесплатных ресурсов;
- Always Free действует без фиксированного срока, но ресурсы должны быть созданы в home region;
- возможна временная нехватка capacity (out of host capacity).

**Критический риск:** Oracle может reclaim idle Always Free compute. По опубликованному правилу для A1 instance рассматривается idle, если в скользящем 7-дневном окне CPU utilization на 95-м перцентиле, network utilization и memory utilization (для A1) одновременно ниже 20%. Это не обычный sleep от отсутствия HTTP-запросов. Бессмысленный HTTP keep-alive сам по себе не гарантирует защиту от reclaim и не должен заменяться искусственной нагрузкой.

**Предварительное назначение:** основная VM для Docker Compose: PostgreSQL, FastAPI/operator API и один объединённый market-observer/Paper worker на первом этапе. Начать с 1 OCPU / 6 GB RAM; при подтверждённой потребности можно перераспределить бесплатный пул, не выходя за совокупные 2 OCPU / 12 GB и месячные часы. Образы и зависимости должны пройти ARM64 compatibility/build test до создания production-like VM.

### Google Cloud Compute Engine — независимый резервный контур ограниченного размера

Официальный Free Tier включает одну non-preemptible e2-micro VM в месяц (1 GB RAM class), до 30 GB-month standard persistent disk и только 1 GB/month outbound data transfer из North America. Разрешённые регионы: us-west1, us-central1, us-east1. Нужен активный Cloud Billing account; превышение free limits в paid billing account тарифицируется. Free Tier не имеет фиксированной даты окончания, но Google может менять условия с уведомлением.

**Назначение:** независимый lightweight watchdog/recovery coordinator, внешний health-check и инструкции восстановления. Не считать эту VM полноценным hot standby торгового ядра: 1 GB RAM, американские регионы и 1 GB egress/month слишком ограничивают полноценную репликацию API/БД и постоянный поток рыночных данных.

Не включать Google Cloud в работу, пока пользователь не создаст/подтвердит аккаунт и не будут настроены ограничения расходов. Budget alerts сами по себе не являются жёстким лимитом расходов.

### Cloudflare R2 — независимое хранилище резервных копий

Официальный free tier R2 Standard: 10 GB-month storage, 1 млн Class A операций и 10 млн Class B операций в месяц; egress из R2 бесплатен. Free tier не распространяется на Infrequent Access. Операции сверх включённых лимитов и превышение storage тарифицируются.

**Назначение:** зашифрованные off-site PostgreSQL backups, recovery manifests, важные immutable research exports и контрольные суммы. R2 — объектное хранилище, а не вычислительный сервер и не замена резервной VM. Сначала измерить реальный объём данных; 10 GB не считать достаточным для бессрочного хранения всех raw market observations.

### Northflank — удобный дополнительный preview/test, не production standby

Текущая официальная Sandbox-подписка указывает до $20/month ресурса Northflank Cloud, два services, два jobs, одну database и always-on/no-sleep. Однако официальная документация прямо предупреждает, что free tier не предназначен для production. Требуется платёжный метод для защиты от злоупотреблений; BYOC compute оплачивается отдельно у облачного провайдера.

**Назначение:** необязательная площадка для preview/integration testing. Не выбирать её как критический резервный торговый узел.

### AWS и Azure — не основной выбор для постоянного бесплатного узла

- AWS Free plan для новых клиентов ограничен шестью месяцами или исчерпанием кредитов; по истечении Free plan аккаунт закрывается автоматически, если не перейти на платный план.
- Azure Linux/Windows VM бесплатны по 750 часов в месяц для указанных типов VM в течение 12 месяцев для новых аккаунтов, а не бессрочно.

Их можно использовать для временных тестов, но не как основу «бесплатного навсегда» production.

## 3. Предлагаемая архитектура

### Primary — OCI A1

- Один ARM64 Linux VM.
- Docker Compose: PostgreSQL, API, один worker для collectors + shadow/Paper jobs, reverse proxy только при необходимости.
- Данные БД и рабочие журналы — на persistent volume; контейнеры не являются источником истины.
- Systemd/Docker restart policies для восстановления процессов.
- Worker tasks должны быть идемпотентными, иметь lease/heartbeat, ограничение повторов и запись прогресса.
- Health endpoints отдельно проверяют API, БД, freshness данных и состояние worker.
- Сначала read-only/shadow/Paper; никаких wallet secrets, signing keys или live transaction sender.

### Secondary — GCP e2-micro (после подтверждения пользователем)

- Внешний независимый мониторинг primary: доступность, heartbeat, состояние последнего успешного цикла, возраст последней записи, disk usage и ошибки.
- Хранение небольшого recovery manifest и runbook.
- Уведомление при сбое; ручное или явно ограниченное восстановление.
- Не копировать весь поток котировок и не запускать второй активный Paper writer.
- Не выполнять автоматический failover БД без fencing/single-writer protection.

### Independent backup — Cloudflare R2

- Ежедневный зашифрованный backup PostgreSQL.
- Отдельная копия важных конфигураций без секретов, migration state, recovery manifest и контрольных сумм.
- Начальная retention policy: 7 daily + 4 weekly + 3 monthly, только если измеренный объём укладывается в free 10 GB; иначе уменьшить retention/объём или запросить отдельное разрешение на расходы.
- Секреты шифрования хранятся вне GitHub и не передаются в чат.
- Проверка восстановления на отдельной временной среде минимум ежемесячно и после изменения backup format.
- GitHub остаётся источником кода; R2 — off-site копией данных/backup, а не единственным архивом.

### Failover

Начальный режим — **cold/warm standby с ручным переключением**, не active-active:

1. Secondary обнаруживает отказ primary.
2. Уведомляет владельца и сохраняет диагностические данные.
3. Primary изолируется/подтверждается как недоступный; исключается одновременная запись в одну БД.
4. Владелец подтверждает восстановление/переключение.
5. Secondary получает последний проверенный backup и запускает только read-only/observer режим до сверки состояния.
6. Paper writer включается только после проверки целостности БД, миграций, последнего ledger sequence и отсутствия split-brain.

Полноценный автоматический failover с непрерывной репликацией и полноценной торговой нагрузкой не помещается надёжно в бесплатные ограничения GCP e2-micro. Это отдельная будущая ступень и может потребовать платного ресурса.

## 4. Keep-Alive и самоподдержание активности

- На Railway можно совмещать полезные polling/collector jobs с поддержанием исходящего трафика там, где это соответствует правилам Railway. Не создавать бессмысленный busy-loop.
- На OCI не рассчитывать на HTTP ping как защиту от idle reclamation: правила используют CPU, сеть и для A1 память за 7 дней. Не генерировать искусственную нагрузку ради превышения порогов.
- На GCP e2-micro VM не нужно «будить» запросами: это обычная non-preemptible VM, работающая постоянно в пределах бесплатного месячного лимита. Нужен мониторинг, а не Keep-Alive.
- В каждом контуре должен быть heartbeat полезной работы: timestamp последнего успешного poll, последнего сохранённого observation, последнего Paper cycle и статуса БД.
- Если облако остановило VM, процесс должен восстановиться после старта; uptime не должен зависеть от фонового цикла внутри той же VM.

## 5. Стоимость и защита от неожиданных расходов

До создания ресурсов:

1. Пользователь выбирает OCI home region осознанно; после выбора его нельзя считать легко переносимым.
2. Проверить, что все ресурсы помечены Always Free Eligible и находятся в home region.
3. Не включать paid upgrade/Pay As You Go и не создавать ресурсы, не отмеченные Always Free, без отдельного согласия.
4. Создать budgets/alerts, compartment quotas и минимальные лимиты там, где доступны. Учитывать, что бюджетные уведомления не всегда блокируют расход.
5. Не создавать платный public load balancer, NAT gateway, managed database, paid logs, paid support или дополнительные IP/storage без предварительной проверки цены.
6. Для Google Cloud — не включать paid billing beyond free limits без отдельного согласия; установить quotas/alerts, понимать, что alerts не являются hard cap.
7. Для R2 — мониторить storage и Class A/B operations; оставаться в Standard free allowance.
8. Проверять счёт/usage еженедельно в первый месяц, затем ежемесячно.

«Ноль долларов» — целевой режим при строгом соблюдении квот, а не гарантия провайдеров. Возможны требования платёжной карты для верификации аккаунта.

## 6. План внедрения

### Phase 0 — подготовка без облачных изменений

- Проверить текущий HEAD рабочей ветки, Dockerfiles, Compose, migrations, зависимости и ARM64 compatibility.
- Отделить stateless API/worker от persistent PostgreSQL data.
- Добавить health endpoints/worker heartbeat только если их ещё нет.
- Подготовить IaC/cloud-init/Compose deployment manifest без секретов.
- Подготовить encrypted backup/restore scripts и проверить локальный restore.
- Добавить CI для amd64 + arm64 build, compose config, migration smoke и backup/restore smoke.
- Убедиться, что ни одна команда не включает live execution/signing.

### Phase 1 — OCI account and primary VM

Требует действия пользователя: регистрация/вход, проверка личности, выбор home region. Ассистент не создаёт аккаунт от имени пользователя и не принимает/не просит реквизиты карты.

После регистрации:
- пользователь показывает доступные Always Free shapes/regions без раскрытия платёжных или секретных данных;
- проверить A1 capacity;
- создать только Always Free eligible VM и storage;
- настроить SSH key пользователя; private key остаётся у пользователя;
- развернуть Docker Compose через контролируемый безопасный путь;
- проверить read-only API, БД, collector, restart/reboot recovery и расходы.

### Phase 2 — R2 backup

- Пользователь создаёт Cloudflare аккаунт/bucket и scoped API token с минимальными правами.
- Секрет вводится только в Cloudflare/VM secret store, не в чат и не Git.
- Выполнить зашифрованный backup, проверить объект, скачать и восстановить в изолированную среду.

### Phase 3 — GCP secondary

- Пользователь создаёт/подтверждает Google Cloud project и billing state.
- Создать только e2-micro в допустимом регионе, диск до 30 GB, ограничить egress.
- Развернуть watchdog/recovery coordinator, настроить alerts.
- Проверить, что он не может создавать live orders и не может стать вторым writer.

### Phase 4 — controlled failover drill

- Имитировать остановку primary в тестовом окне.
- Проверить обнаружение отказа, backup age, restore, single-writer lock, ручное переключение и обратный failback.
- Только после успешного drill использовать инфраструктуру для длительного shadow/Paper режима.

## 7. Что требуется от пользователя

1. Создать/войти в Oracle Cloud аккаунт и выбрать home region. Не переходить на платный план.
2. Сообщить, когда откроется OCI Console; прислать только названия доступных Always Free shapes/регионов и сообщения об ошибках. Не присылать номер карты, CVV, пароли, API keys или private SSH keys.
3. После OCI подготовить отдельный Cloudflare аккаунт для R2.
4. Google Cloud — третий шаг; его не требуется регистрировать до того, как станет ясно, что e2-micro действительно нужен как независимый монитор.

До этих пользовательских шагов облачные аккаунты, VM, buckets и расходы не создаются.

## 8. Официальные источники

- Oracle Always Free resources: https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm
- Oracle Free Tier and account terms: https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier.htm
- Google Cloud Free Tier limits: https://docs.cloud.google.com/free/docs/free-cloud-features
- Google Cloud Storage free limits: https://cloud.google.com/storage/pricing
- Cloudflare R2 pricing/free tier: https://developers.cloudflare.com/r2/pricing/
- Northflank pricing: https://northflank.com/pricing
- Northflank sandbox limitations: https://northflank.com/docs/v1/application/billing/pricing-on-northflank
- AWS Free plan terms: https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html
- Azure free services: https://learn.microsoft.com/en-us/training/modules/create-an-azure-account/1-introduction

---
**Итоговое решение:** OCI A1 — основной compute-кандидат; Cloudflare R2 — независимые encrypted backups; Google Cloud e2-micro — ограниченный независимый watchdog/recovery coordinator после отдельной проверки billing; Northflank — только preview/test. Ни один free-tier не считается production SLA. Не использовать искусственную нагрузку для обхода idle policies.
