import { defineRailway, project, service, github, postgres, preserve } from "railway/iac";

export default defineRailway(() => {
  const db = postgres("Postgres");

  const api = service("api", {
    source: github("russer111/test-connection", {
      branch: "foundation/modular-bot",
      rootDirectory: ".",
    }),
    build: { builder: "RAILPACK" },
    start: "sh -c 'alembic upgrade head && exec uvicorn bot.api:app --host 0.0.0.0 --port ${PORT:-8000}'",
    healthcheck: "/ready",
    env: {
      DATABASE_URL: db.env.DATABASE_URL,
      ADMIN_API_TOKEN: preserve(),
      APP_ENV: preserve(),
      LOG_LEVEL: preserve(),
      PAPER_OBSERVER_ASSET_IDS: preserve(),
      PAPER_OBSERVER_ENABLED: preserve(),
      PAPER_OBSERVER_INTERVAL_SECONDS: preserve(),
      PAPER_OBSERVER_MAX_MARK_AGE_SECONDS: preserve(),
      PAPER_OBSERVER_RUN_ID: preserve(),
      PAPER_OBSERVER_STRATEGY_ID: preserve(),
    },
  });

  return project("THORCHAIN BTC ACCUMULATOR", {
    resources: [db, api],
  });
});
