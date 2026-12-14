# DSA Web

React and TypeScript frontend for Daily Stock Analysis (DSA). The app runs with the FastAPI backend and is also served as part of the repository's Web workspace; see the [root README](../../readme.md#-daily-stock-analysis-dsa-user-guide) for the full product guide.

## Contents

- [Quick start](#quick-start)
- [Application pages](#application-pages)
- [Workflows and shared features](#workflows-and-shared-features)
  - [Data sources and web search](#data-sources-and-web-search)
- [Development](#development)
  - [Tech stack](#tech-stack)
  - [Scripts and local servers](#scripts-and-local-servers)
  - [Maintaining tests](#maintaining-tests)
- [Feature guides](#feature-guides)
  - [Strategy skills](#strategy-skills)
    - [Trading strategies](#trading-strategies)
  - [Stock autocomplete catalog](#stock-autocomplete-catalog)
  - [Alert Center](#alert-center)
  - [Email notifications](#email-notifications)
- [Analysis context pack](#analysis-context-pack)

## Quick start

Requirements: Node.js 22.22.2+, 24.15+, or 26.x and npm 10 or newer.
Node.js 24 LTS is recommended. Start the backend in one terminal from the repository root:

```powershell
python -m ai_stock.web_server
```

Then start the frontend from `apps/dsa-web`:

```bash
npm install
npm run dev
```

Open <http://localhost:5173>. Vite proxies `/api` requests to `http://127.0.0.1:8000` by default. Set `DSA_WEB_API_PROXY_TARGET` in the frontend process environment to use another backend. Most pages need the backend to load data.

## Application pages

| Route | Page | What you can do |
| --- | --- | --- |
| `/` | Home | Start analysis, follow task progress, review the market, browse history, and read Markdown reports |
| `/chat` | Ask Stock | Analyze configured stocks using a selected strategy |
| `/decision-signals` | Decision Signals | Review action tendency, evidence, risks, and follow-up watch conditions |
| `/backtest` | Backtest | Evaluate historical rules against available market data |
| `/alerts` | Alerts | Manage alert rules and review triggered, skipped, or degraded results |
| `/usage` | Token Usage | Track LLM token usage |
| `/settings` | Settings | Configure LLM providers, notifications, data sources, and runtime options |

The sidebar language switch applies to the AI model settings editor, including
provider presets, runtime controls, configuration help and local test/save
feedback. Switching between English and Chinese preserves unsaved edits and
does not repeat provider requests. Messages returned by the backend or provider
remain in their original language.

Settings dropdowns show the configured value or the field's default when unset,
without a "Select" placeholder option. Viewing an inherited default does not
save an explicit override. Meaningful choices such as "Not set" remain available.

The Alert Center also follows the sidebar language for its page title, trigger
history, market-phase labels, notification attempts, validation and local
create/test feedback. Language changes preserve form drafts and loaded records
without repeating API calls. Generated rule names and backend diagnostics remain
unchanged.

## Workflows and shared features

### Analysis and reports

Home automatically opens the top historical report shown in the left stock list.
When history is empty, it displays "Enter a stock code to analyze."
Report overviews do not include Watchlist actions; the market-sentiment card
aligns with the top of the report overview.

From the home page, select a symbol to start an analysis and follow its task
progress. Reports include the conclusion, risks, data-source context, and any
available quality details; completed reports are available in history. Reports
are research aids and do not guarantee future results.

Market review is a separate workflow from single-stock analysis. Start it
from the Web app; it uses market-wide context where supported.

### Data sources and web search

DSA uses stock-data integrations for prices, trading history, and other market
figures. Web-search services find news, announcements, and other online
context; they are not stock-price feeds or the AI model that produces a report.
The **Settings → Data sources** panel lists both groups and keeps the remaining
market and news options together. The provider list describes available
integrations, not live service health.

#### Stock-data integrations

| Integration | Main use | Configuration |
| --- | --- | --- |
| efinance | Chinese A-share data and quotes | Initialized by default |
| Tencent | A-share daily price history | Initialized by default |
| AKShare | A-share data and quotes from multiple sources | Initialized by default |
| Yahoo Finance | US stock and index data | Initialized by default |
| Finnhub | US stock data | Optional; set `FINNHUB_API_KEY` in the backend environment or `.env` |
| Alpha Vantage | US stock data | Optional; set `ALPHAVANTAGE_API_KEY` in the backend environment or `.env` |

Finnhub and Alpha Vantage keys are not editable in Web Settings. Restart the
backend after changing them in its environment or `.env`.

These are six integrations, not necessarily six independent underlying data
providers. Available fields and freshness vary by source and market. DSA can
fall back between sources; Yahoo Finance also uses Stooq as a US-quote fallback.
A-share quote priority is configurable in Settings. For US daily history,
configured Finnhub and Alpha Vantage are tried before Yahoo Finance; US index
history has a separate route.

#### Web-search services

| Service | Configuration |
| --- | --- |
| Anspire Search | `ANSPIRE_API_KEYS` |
| Bocha | `BOCHA_API_KEYS` |
| Tavily | `TAVILY_API_KEYS` |
| Brave Search | `BRAVE_API_KEYS` |
| SerpAPI | `SERPAPI_API_KEYS` |
| SearXNG | No API key; DSA automatically discovers public instances |

The five API-key services can be configured under **Settings → Data sources**.
Keys are optional, and configured services may have usage limits or charges.
Search behavior varies by workflow: stock-news searches try providers in order
and may use cached results, while comprehensive intelligence searches rotate
among available providers. A configured key therefore does not mean every
search uses that service. Public SearXNG instance availability can vary.

### Ask Stock chat

Saved conversations open at the top so they can be read from the beginning.
Sending a new analysis still follows the latest messages; scrolling up pauses
that behavior, and the jump-to-latest button resumes it.
Ask does not display or change context-compression settings; existing backend
configuration remains unchanged.

The `/chat` page supports repeated analyses using configured models and the
application's existing stock-data, analysis, and strategy tools. Built-in
strategies can be selected explicitly; experimental multi-agent modes depend on
the backend configuration. Provider setup is covered in the
[LLM provider guide](../../ai_stock/llm/llm-providers.md).

Ask selects one strategy at a time, defaulting to Bullish Trend when available.
If it is unavailable, Ask selects the catalog's default or the first available
strategy. If the strategy catalog cannot be loaded or is empty, retry
before sending a question.
Strategy and stock labels share a left column, with their radio groups aligned.
The eight built-in strategies use four columns and two rows on desktop; mobile
keeps two columns in the collapsible picker.

Ask displays up to the first six distinct stocks from `STOCK_LIST`, selecting
the first by default. The selected stock is the analysis target even when a
linked report mentions another stock. An empty list prevents sending until
stocks are configured. Retry if the list cannot load.
For Docker, startup-injected `STOCK_LIST` is used when no saved value exists;
a saved value takes precedence, including an explicitly empty list. Recreate
the container to apply changes to its startup environment.
When both a stock and strategy are selected, Ask displays a read-only generated
prompt. Changing either selection updates the prompt; quick questions also use
the selected stock.

Send resolves history by stock code and strategy ID, independently of UI language
or the currently selected history item. It reuses a matching conversation or
creates a new history item when the analysis starts. An older conversation is
reused only if all its user messages match that topic's generated prompts;
mixed-topic histories remain unchanged.
Each topic retains at most five AI responses and their corresponding prompts.
Saving a sixth response permanently removes the oldest complete turn and its
provider traces, and invalidates any summary of deleted messages. This limit is
enforced in the database, not just hidden in the UI. Deleting a conversation also
removes its topic mapping, so the next Send starts fresh.
Ask context compression is enabled by default. When its token threshold is
exceeded, it can summarize older visible history while preserving recent user
turns and their replies in full. The default balanced profile protects five
turns; a blank protected-turn setting follows the selected profile. The separate
five-response retention limit still applies and can delete older turns.
In Settings → Agent, use **Summarize older Ask history** to turn this on or off;
its style, token threshold, and protected turns are under **Advanced options**.
The inputs show the selected style's defaults until you enter an override;
clearing an override restores the style default without saving a fixed value.
Set `AGENT_CONTEXT_COMPRESSION_ENABLED=false` to disable compression.
The backend creates `analysis_conversation_topics` automatically on startup.
Deploy the updated backend and frontend together. API callers that omit
`analysis_topic` do not use topic-based retention.

The sidebar language switch applies to Ask controls, built-in strategy labels
and descriptions, quick questions, conversation dates, local feedback and
Markdown export headings. Switching languages preserves strategy selections and
conversation content without restarting requests. Saved titles, user messages,
AI responses, provider progress and skill metadata remain in their original
language; the UI switch does not translate existing answers. The generated
prompt follows the selected UI language.

### Backtesting and decision signals

Backtesting evaluates historical rules against available market data. Results
depend on market coverage, trading calendars, and data quality; they are not
guarantees of future performance.

Decision signals organize an analysis into an action tendency, evidence, risks,
and follow-up watch conditions. Signals can be queried and evaluated against
subsequent daily bars. They do not place orders.

The AI Signals page shows only the first six stocks in the ordered watchlist.
Choose all of them or one stock; action and status filters apply immediately,
with market, phase, and source under More filters. Reset restores the default
active-signal view. Refresh reloads the watchlist as well as signals and
statistics. Outcome statistics follow the selected stocks but not the other
filters, and exclude archived signals by default. An empty or unavailable
watchlist does not show unrestricted results. Other API clients retain their
existing unrestricted behavior unless they provide a stock-code scope.
Deploy the backend and frontend together; the page rejects scoped responses from
older backends that do not support the stock filter.

While the Web backend is running, one background evaluator per database processes
the first six watchlist stocks at startup and every six hours, processing up to
100 signals per stock per cycle. It retries missing
or insufficient price history using configured market-data providers, with at
most three history fetches per stock per cycle; provider limits or charges may
apply. It uses completed market days and does not require the page to be open.
The page updates its statistics periodically while visible. If DSA is stopped,
evaluation resumes after it restarts.

An outcome compares the signal-date close with the close after the signal's
supported 1-, 3-, 5-, or 10-day horizon. Buy/add, hold, and reduce/sell/avoid
have different direction rules explained on the page. Watch and alert signals
are non-directional and cannot be scored; unsupported horizons and missing
prices are also shown as unable. Missing data is retried in later cycles.
The hit rate excludes neutral and unable outcomes. These results are not
simulated trading returns and do not test target or stop prices.

### Alerts and notifications

The [Alert Center](#alert-center) supports percentage price-change rules for a
single symbol. Alert evaluation and email delivery are described in that guide
and the [email notification guide](#email-notifications).

### Symbol lookup

Autocomplete searches the local catalog by symbol, name, alias, full pinyin, or
pinyin initials; see the [stock autocomplete catalog guide](#stock-autocomplete-catalog).
Configure the analysis stock list in the repository's `.env` file using
`STOCK_LIST`.

### Access and troubleshooting

When running the frontend separately, start the FastAPI backend and use the
configured Vite proxy. If a page loads but API calls fail, check `/health` or
`/api/health`, confirm `/docs` is available, and inspect backend logs. For
remote access, keep the service behind a trusted network boundary or an
authenticated HTTPS reverse proxy. The application has no built-in
authentication; do not expose its settings or API directly to the public
Internet.

## Development

### Tech stack

- React 19 + TypeScript, React Router
- Vite 8 (dev server and build), Tailwind CSS 4
- Zustand for state, Axios for API calls, Recharts for charts
- Vitest + Testing Library for unit/component tests
- E2E tests live in separate packages: [`apps/dsa-web-playwright-tests`](../dsa-web-playwright-tests/Readme.md) (Playwright) and [`apps/dsa-web-cypress-tests`](../dsa-web-cypress-tests/Readme.md) (Cypress, Page Object Model)

The frontend uses TypeScript 6 to stay within `typescript-eslint`'s supported
peer range. `@vitejs/plugin-react` 5.2 supports Vite 8 and the existing Babel
React Compiler configuration; plugin-react 6 removes that `babel` option.
Do not bypass these compatibility checks with `--force` or `--legacy-peer-deps`.
The separate browser-test packages can use TypeScript 7 because they do not
depend on `typescript-eslint`.

### Scripts and local servers

```bash
cd apps/dsa-web
npm install
npm run dev        # Vite dev server at http://localhost:5173
```

The dev server proxies `/api` to a backend (see `vite.config.ts`). Start the backend separately for any page that calls the API (most pages do):

```powershell
# from the repo root, in a separate terminal
python -m ai_stock.web_server
```

The proxy defaults to `http://127.0.0.1:8000`. To use a different backend,
export `DSA_WEB_API_PROXY_TARGET` in the shell running `npm run dev`.
The [Playwright package](../dsa-web-playwright-tests/Readme.md) sets this to
`http://127.0.0.1:18000` for its isolated test backend; normal development
is unchanged.

Other scripts (run from `apps/dsa-web`):

```bash
npm run build       # type-check (tsc -b) and production build
npm run preview      # preview the production build
npm run lint         # ESLint
npm run format:check # check frontend formatting without modifying files
npm run format       # apply frontend formatting
```

Prettier covers JS, TS, and CSS in `src/` and `tests/`, root JS/TS
configuration, and `index.html`. Generated assets, `public/`, `temps/`,
lockfiles, Markdown, and Python are outside this scope. The frontend Git
attributes enforce LF line endings for the formatted file types. CI checks the
same scope in GitHub Actions.

## Maintaining Tests

All commands below are run from `apps/dsa-web`:

```bash
cd apps/dsa-web
```

### Unit / Component Tests (Vitest)

```bash
npm test                 # vitest run
```

- Specs live beside the code under `src/**/__tests__/` and in `tests/` (e.g. i18n fallback, theme tokens, UI governance checks).
- Uses `jsdom` + Testing Library; setup file is `src/setupTests.ts` (see `vitest.config.ts`).
- Add new tests next to the component/module they cover, following the existing `*.test.ts(x)` naming.

### E2E Tests

E2E tests live in separate sibling packages, not in this folder:

- **Playwright** ([`apps/dsa-web-playwright-tests`](../dsa-web-playwright-tests/Readme.md)): Smoke tests covering the home dashboard, chat, and report flows. Auto-starts backend and frontend servers.
- **Cypress** ([`apps/dsa-web-cypress-tests`](../dsa-web-cypress-tests/Readme.md)): Page Object Model tests with Allure reporting.

Start the backend and/or `npm run dev` here first, then follow the respective package's README to run or add specs.

### Adding New Tests

- Prefer Vitest + Testing Library for component/unit behavior that doesn't need a real backend.
- For E2E tests, choose the appropriate package: Playwright for backend-backed flows, Cypress for page-object-based UI coverage.
- Keep assertions on stable text/roles/ids rather than styling classes, and avoid hardcoding secrets — use environment variables.

## Feature guides

## Strategy skills

### Trading Strategies

The eight built-in strategies are defined in YAML files in the
[`ai_stock/strategies/`](../../ai_stock/strategies/) directory and loaded
automatically at runtime for chat and analysis.

Multi-agent analysis always uses available analysis history and backtest data
for memory and confidence calibration. Calibration remains neutral until enough
backtest samples exist. A legacy `AGENT_MEMORY_ENABLED` value is ignored.
Strategy opinions are also always weighted using available backtest performance;
insufficient samples receive neutral weights. Legacy `AGENT_SKILL_AUTOWEIGHT`
and `AGENT_STRATEGY_AUTOWEIGHT` values are ignored.

In the user interface and documentation, these capabilities are called
"strategies". In code, configuration, and API fields, they are called `skill`,
meaning a reusable strategy capability.

### Agent analysis and Ask

Enabling Agent analysis makes stock analyses use the Agent pipeline by default
and allows Ask. A working model is still required. Agent Architecture selects
the single-Agent or multi-Agent implementation.

When Agent analysis is off, a strategy selected for an analysis or specific
IDs configured in Agent Strategies (`AGENT_SKILLS`) still cause that analysis
to use the Agent pipeline. An empty list or a list containing only `all` does
not activate it by itself. Without those selections, stock analysis uses the
regular flow.

Ask has a separate availability check: explicitly setting `AGENT_MODE=false`
blocks Ask, while leaving it unset can allow Ask when a primary model is
configured. A switch shown as off does not by itself distinguish an unset value
from an explicitly saved `false`. If it already appears off and Save is
unavailable, save it on first, then turn it off and save again to explicitly
block Ask. Ask is temporarily allowed after saving it on.

### Choosing specialist strategies

The strategy selection setting applies only when Agent Architecture is
**Multi Agent** and Orchestrator Mode is **Specialist**. If an analysis requests
a strategy explicitly, that choice takes priority; Ask always sends its selected
strategy. Otherwise, automatic mode matches strategies to the technical agent's
market assessment, while configured mode uses valid IDs from Agent Strategies
(`AGENT_SKILLS`). At most three specialists are selected. If no market condition
matches, or the configured list contains no valid IDs, default strategies are used.
The setting does not affect strategy routing in other Agent modes.

### Core Trading Principles

| Number | Principle |
| ------ | --------- |
| 1 | Strict entry: consider entry only when the deviation rate is below 5%. |
| 2 | Trend trading: bullish alignment of MA5 > MA10 > MA20. |
| 3 | Efficiency first: use volume to confirm the trend. |
| 4 | Entry preference: favor pullbacks to moving average support. |
| 5 | Risk screening: adverse news can veto a trade. |
| 6 | Price-volume alignment: use volume to validate price movements. |
| 7 | Relax standards appropriately for strong-trending sector leaders. |

## Stock Autocomplete Catalog

The Web app searches a local catalog served at `/stocks.index.json`. The bundled
[`stocks.index.json`](public/stocks.index.json) supports stock codes, names,
aliases, full pinyin, and pinyin initials. Searching this catalog does not call
a market-data provider or require a provider token.

### Updating the bundled catalog

The generated index is checked in at
[`public/stocks.index.json`](public/stocks.index.json) and served by the Web app.
The repository no longer includes a catalog generation script. To change the
bundled catalog, update the JSON asset through the project's chosen
data-maintenance process and review the change before deploying it.

If a rebuild is incorrect, restore the previous bundled index from version
control and redeploy the Web assets. Market-data provider routing and analysis
configuration are unchanged by an index rebuild.

## Alert Center

The alert center currently supports one rule type: **percentage price change**
(`price_change_percent`). It evaluates the percentage change reported by the
current real-time quote. It does not compare the current price with the previous
polling cycle, and it is not a fixed-price alert.

### Create a rule

Create rules from the Web app's **Alerts** page or through the API. The Web form
supports the following fields:

| Field | Supported values and meaning |
| --- | --- |
| `alert_type` | `price_change_percent` only |
| `target_scope` | `single_symbol` only |
| `target` | A single stock symbol; the Web form lists symbols from `STOCK_LIST` |
| `parameters.direction` | `up` or `down` |
| `parameters.change_pct` | A finite number greater than zero, in percent; `3` means 3% |
| `severity` | `info`, `warning`, or `critical` |
| `enabled` | Whether the background worker evaluates the rule |

An `up` rule triggers when the quote's change percentage is greater than or equal
to the positive threshold. A `down` rule triggers when it is less than or equal to
the negative threshold; enter the threshold as a positive number for either
direction. If a quote or valid change percentage is unavailable, evaluation is
skipped. Evaluation errors are recorded as failures with sanitized diagnostics.
A failed rule does not stop the worker from evaluating other rules.
The backend generates each rule's display name from its symbol and change
parameters; clients do not provide a custom name.

Example request for `POST /api/v1/alerts/rules`:

```json
{
  "target_scope": "single_symbol",
  "target": "600519",
  "alert_type": "price_change_percent",
  "parameters": {"direction": "down", "change_pct": 3},
  "severity": "warning",
  "enabled": true
}
```

### Background evaluation and notifications

The Web backend automatically starts alert monitoring when launched with
`python -m ai_stock.web_server` or directly through the FastAPI app. No additional command
is needed to receive alert emails. Keep the
backend running, configure SMTP settings, and enable the desired alert rules.
Monitoring is always enabled while the backend is running. Set the polling interval with:

```dotenv
AGENT_EVENT_MONITOR_INTERVAL_MINUTES=5
```

The worker runs immediately when the backend starts, then polls at the configured
interval (default: five minutes). It loads enabled rules from the database.
Rules created or changed through
the Web app or API are picked up on a subsequent poll without restarting.
Interval changes saved in Web Settings apply to that backend within approximately
five seconds, without a restart. The retired `AGENT_EVENT_MONITOR_ENABLED` setting
is ignored, including existing `false` values; disable individual rules in Alerts
to stop evaluating them.
Manual environment/file changes require a backend restart.

Web workers and containers sharing the same MySQL database elect one
monitor using a database connection lock, preventing duplicate polling and emails.
Shutdown waits for an in-progress evaluation/send to finish before releasing
ownership; another running instance can then take over. Each process must use
the same effective monitoring and email configuration because any instance can
become the monitor. No database schema migration is required.

For the included Docker Compose setup, rebuild and recreate the `server` service
to deploy this behavior. The former analyzer service has been removed; stop any
old analyzer container during upgrade so that it does not continue running old code.
The rule's **Test** button performs a one-time evaluation only; it does not
send email or enable background monitoring.

Triggered alerts are sent through the configured email transport; no
per-alert channel setting is needed. Configure SMTP settings as described in
the [email notification guide](#email-notifications). Notification noise
controls also apply to alerts.

Database rules use a 24-hour cooldown by default. Set
`cooldown_policy.cooldown_seconds` to override it; `0` disables the rule
cooldown. A new database cooldown starts only after a real notification channel
succeeds. Failed delivery, no available channel, or gateway suppression does not
start a new cooldown. Cooldown-suppressed alerts are still recorded as notification
attempts.

The retired `AGENT_EVENT_ALERT_RULES_JSON` setting is no longer evaluated.
Recreate any rules that existed only in that setting in the Web alert center.
Existing environment files and alert history are not rewritten.

### API and stored records

| Operation | Endpoint |
| --- | --- |
| Create / list rules | `POST /api/v1/alerts/rules` / `GET /api/v1/alerts/rules` |
| Get / update / delete a rule | `GET` / `PATCH` / `DELETE /api/v1/alerts/rules/{rule_id}` |
| Enable / disable a rule | `POST /api/v1/alerts/rules/{rule_id}/enable` or `/disable` |
| Dry-run a rule | `POST /api/v1/alerts/rules/{rule_id}/test` |
| List trigger history | `GET /api/v1/alerts/triggers` |
| List notification attempts | `GET /api/v1/alerts/notifications` |

The rule-list endpoint supports filters for `enabled`, `alert_type`,
`target_scope`, `target`, and `source`. Trigger history can be filtered by
`rule_id`, `target`, and `status`; notification attempts can be filtered by
`trigger_id`, `channel`, and `success`. All three list endpoints are paginated.
Unsupported alert types and target scopes are rejected.

The dry-run endpoint evaluates the rule without sending email or writing trigger
history or notification attempts. Background evaluation records triggered,
skipped, degraded, and failed results.

Alert data is stored in `alert_rules`, `alert_triggers`, `alert_notifications`,
and `alert_cooldowns`. Trigger records include the observed value, threshold,
reason, data source, available quote timestamp, and status. Alert history may
also include analysis-stage summaries and decision-signal context; alerts do not
introduce automatic trading behavior.

### Cleanup, deployment, and rollback

When the alert repository is initialized (for example, on an alert API request or
when the background worker starts), it permanently deletes rules whose
`alert_type` is not `price_change_percent` or whose `target_scope` is not
`single_symbol`. The deletion is transactional and idempotent. Retired alert
types also have their trigger history, notification attempts, and cooldown
records removed; deleted watchlist-scope rules retain their trigger and
notification history, while their cooldown records are removed. Supported
percentage-change rules and their records are preserved. Unlinked legacy history
is not deleted.

Unsupported rules in private environment configuration are not removed from the
file; invalid entries are skipped at runtime and should be cleaned up manually.
After deploying, restart the backend and update the Web frontend assets.
An already running process does not load the new application code automatically.

If rollback may be needed, back up the database and private configuration before
starting the new version. Restoring the previous code and frontend assets restores
the old behavior, but **cannot recover data already deleted by the new version**.
Recovery of deleted database records requires a database backup.

## Email notifications

SMTP email is the only supported notification transport for analysis reports and
event-driven alerts. Other channel senders, settings, and notification test options
have been removed. Local report saving remains available without email credentials.

### Configuration

Set these values in `.env`, the process environment, or Web Settings → Notifications:

```dotenv
EMAIL_SENDER=sender@example.com
EMAIL_PASSWORD=your_smtp_authorization_code
EMAIL_RECEIVERS=recipient@example.com
EMAIL_SENDER_NAME=DSA
```

Use an SMTP authorization/app password where required. Never commit real
credentials. The SMTP host is detected from the sender's domain. Supported
providers include QQ, 163, and Gmail. OAuth2-only Outlook/Exchange tenants are
not supported.

`EMAIL_SENDER` and `EMAIL_PASSWORD` must both be configured. `EMAIL_RECEIVERS` is a
comma-separated list; leaving it empty sends to the sender. `EMAIL_SENDER_NAME`
controls the displayed sender name.

### Testing and delivery diagnostics

For API compatibility, `POST /api/v1/system/config/notification/test-channel`
remains available and accepts only `email`.

Use Web Settings → Notifications to configure email and send a test message.
SMTP delivery failures are reported without exposing credentials or invalidating
the analysis report. Report history retains delivery diagnostics.

### Recipient groups and report options

Numbered stock/email groups are supported in `.env` or the process environment:

```dotenv
STOCK_GROUP_1=600519,300750
EMAIL_GROUP_1=team@example.com
```

Groups select recipients, not the analysis universe: `STOCK_LIST` supplies
the configured stock list. Each stock report uses its matching group;
unmatched stocks use the default recipients.

When email notifications are enabled and configured, each completed stock
analysis sends a separate email when its API request enables notifications.
Web analysis, market review, and alerts remain independent notification workflows.
The retired `SINGLE_STOCK_NOTIFY`, `REPORT_TYPE`, and `MERGE_EMAIL_NOTIFICATION`
environment settings are ignored; the Web/API analysis request controls report
format and whether to notify. Batch/combined-report delivery has been removed.

`REPORT_SHOW_LLM_MODEL`, report integrity, and history-comparison controls
remain supported.

The sidebar language is shared by the UI and new reports.
It is saved in `STATE_DIR/system-language`; all DSA Web processes
that should share the setting must use the same persistent `STATE_DIR`. Before
the first sidebar change, the existing `REPORT_LANGUAGE` configuration supplies
the initial language (default `zh`). Existing reports keep their original language.

When `REPORT_SHOW_LLM_MODEL` is enabled, report footers also show the current
configured LLM temperature. Some models use the provider's default temperature
instead, and the current value may differ from that used for an older analysis.
The Web report and history show the temperature recorded for the actual model
call instead. Older reports and calls using a provider default may not have a
recorded value; the Web UI marks those cases as unavailable.
Token usage logs do not record temperature; model totals can include calls
made at different temperatures.

For inline-image emails, set `MARKDOWN_TO_IMAGE_CHANNELS=email` and install the
conversion tool required by `MD2IMG_ENGINE`. Conversion failures fall back to the
regular email report. `MARKDOWN_TO_IMAGE_MAX_CHARS` limits conversion size.

### Notification noise controls

Deduplication, cooldown, notification timezone, and minimum severity remain
available through `NOTIFICATION_DEDUP_TTL_SECONDS`,
`NOTIFICATION_COOLDOWN_SECONDS`, `NOTIFICATION_TIMEZONE`, and
`NOTIFICATION_MIN_SEVERITY`. The static-notification timezone defaults to
`Asia/Shanghai` when unset or blank; set another IANA timezone to override it.
This setting does not change alert scheduling. Existing
`NOTIFICATION_QUIET_HOURS` values are ignored and are not removed from `.env`.

### Migration and deployment

- Remove old bot, webhook, and push-provider notification variables from local,
  Docker, and GitHub Actions configurations. Existing `.env` files are
  not automatically rewritten; retired variables are ignored at startup with a
  warning and excluded from both settings values and the schema.
- Update requests containing retired channel settings are rejected with
  `unsupported_notification_setting`.
- Replace old route lists and image-channel lists with `email` or clear them.
  An old route containing only removed channels does not enable email implicitly.
- Restart/rebuild the backend and Web app after deployment to replace previously
  served settings/UI assets.

To roll back this intentional removal, restore the preceding application version
and its frontend assets. Retain a private configuration backup if needed; do not
restore obsolete secrets into source control.

## Analysis context pack

The `AnalysisContextPack` is an internal, versioned envelope that describes the
inputs available to a stock analysis and the quality or limitations of those
inputs. The pipeline builds it from artifacts it has already fetched. It does
not introduce another data-fetching path.

The full pack is used to create two separate outputs:

1. A low-sensitivity `analysis_context_pack_summary` for ordinary and Agent
   analysis prompts.
2. A whitelisted `analysis_context_pack_overview` for reports and history APIs.

The full pack is not itself a public API contract. Its version is currently
`PACK_VERSION = "1.0"`. There is no dedicated environment switch for disabling
pack construction or prompt-summary generation.

### Data flow

For ordinary and Agent analysis, `StockAnalysisPipeline` assembles
`PipelineAnalysisArtifacts`, calls `AnalysisContextBuilder.build()`, then
renders the prompt summary and public overview. If pack output generation fails,
the pipeline logs a warning and continues without those outputs.

The builder is an assembler: it consumes the pipeline's current artifacts and
does not independently call the database, fetchers, search services, Agent
tools, or market-data providers. Its main input fields are:

| Artifact | Used for |
| --- | --- |
| `code`, `stock_name`, `market` | The pack subject |
| `phase` | The market-phase context already resolved by the caller |
| `base_context` | Recent daily-bar context |
| `enhanced_context` | Intraday/estimated-bar indicators and quote metadata |
| `realtime_quote` | Quote data and its source/timestamp |
| `trend_result` | Technical-analysis block |
| `chip_data` | Chip-distribution block |
| `fundamental_context` | Fundamental status, coverage, and source chain |
| `news_context`, `news_result_count` | News availability and result count |
| `metadata` | Additional non-payload metadata, including trigger source |

The builder also offers `build_batch()` to assemble multiple packs from the
same artifact structure.

### Pack structure and block behavior

The top-level envelope contains `pack_version`, `subject`, `phase`, `blocks`,
`data_quality`, `metadata`, and `created_at`. The subject contains `code`,
optional `stock_name`, and optional `market`. `created_at` is a datetime
serialized as ISO 8601; item and block timestamps, when present, must also be
ISO 8601 datetimes. A calendar date by itself is kept as a value or metadata,
not as a timestamp.

Each block has a status, items, optional source and timestamp, warnings, and
metadata. Each item has a status and may carry a value, source, timestamp,
fallback source, missing reason, warnings, and metadata. The builder currently
creates these blocks:

| Block | Current inputs and behavior |
| --- | --- |
| `quote` | Uses the existing real-time quote. Explicit stale markers take precedence over fallback markers; otherwise a quote with a fallback source is `fallback`, and an ordinary quote is `available`. Missing quotes are `missing`. |
| `daily_bars` | Uses `base_context.today`, `base_context.yesterday`, and `base_context.date`. Both bars present means `available`; only one means `partial`; neither or an explicit `data_missing` means `missing`. |
| `technical` | Uses `trend_result`. A real-time overlay or an explicitly partial/estimated current bar marks the block `partial`, with an `intraday_realtime_overlay` warning. Missing trend data is `missing`. |
| `chip` | Uses `chip_data`. Missing data is `missing`, unless input metadata explicitly marks chip data unsupported, in which case it is `not_supported`. |
| `fundamentals` | Maps input statuses `ok`/`available`, `not_supported`, `partial`, and `failed` to the corresponding pack states. A failed fundamental pipeline uses the stable reason `fundamental_pipeline_failed`; raw error text is not included. |
| `news` | Non-empty `news_context` is `available`; absent or blank content is `missing`. `news_result_count`, when provided, is recorded in pack metadata. |

`phase` remains a dictionary supplied by the caller; the pack does not define a
separate market-phase enum. Daily market context is a related but separate
pipeline feature: its prompt summary and guardrails are not the same field as
the pack's `phase`.

### Data-quality states and score

The states below describe the quality or availability of input data. They do not
indicate whether the analysis, alert, backtest, or notification operation
succeeded.

| State | Meaning |
| --- | --- |
| `available` | Data is present and usable in the current path. |
| `missing` | Data expected by the current path was not available. |
| `not_supported` | The market, source, or path does not support this data. |
| `fallback` | A secondary source or fallback path supplied the data. |
| `stale` | Data is present but explicitly marked as not fresh enough. |
| `estimated` | The value is an estimate, not a complete observation. |
| `partial` | A block is only partly available, or uses an intraday overlay. |
| `fetch_failed` | A data fetch was attempted and explicitly failed. |

The builder assigns status scores of `available` 100, `partial` 75,
`estimated` 75, `not_supported` 70, `fallback` 65, `stale` 50, `missing` 35,
and `fetch_failed` 25. It calculates the weighted overall score using these
block weights:

| Block | Weight |
| --- | ---: |
| `quote` | 25 |
| `daily_bars` | 25 |
| `technical` | 25 |
| `news` | 10 |
| `fundamentals` | 10 |
| `chip` | 5 |

The overall score is rounded to an integer from 0 to 100. Levels are `good` at
85 or above, `usable` at 70–84, `limited` at 55–69, and `poor` below 55.
Limitations are selected from block states using a separate rule: core blocks
(`quote`, `daily_bars`, `technical`) report stale, fallback, missing,
fetch-failed, partial, or estimated states; auxiliary blocks (`news`,
`fundamentals`, `chip`) report stale, fallback, or fetch-failed states. At most
five limitations are emitted.

These scores are comparative quality signals, not probabilities or guarantees
about the correctness of an analysis.

### Prompt summary and public overview

#### Prompt summary

The prompt renderer intentionally ignores item `value` fields. The
`analysis_context_pack_summary` can include the subject, pack version, block
statuses, sources, warning codes, missing reasons, news result count, quality
score/level, limitations, and phase-related data constraints. It is rendered in
the selected report language and passed to ordinary analysis and Agent
workflows.

This restriction applies to the pack summary only. Other analysis prompt
sections may contain input data under their existing contracts.

#### Public overview

`render_analysis_context_pack_overview()` projects a whitelist rather than
returning the full pack or prompt summary. The overview includes:

- Pack version, creation time, and subject identifiers.
- Per-block key, label, status, source, warnings, and missing reasons.
- Counts by data-quality status.
- Overall score, quality level, approved block scores, and limitations.
- Top-level warnings and safe metadata such as trigger source and news result
  count.

Persisted overviews are validated and sanitized again when extracted from a
context snapshot. The raw `context_snapshot` API view removes the top-level
overview and market-phase summary because they are exposed as separate
structured fields; it also removes selected context-only fields such as
portfolio and daily-market summaries.

The overview can appear in report details, history responses, analysis
responses, completed task results, and Web report views when available. The Web
report uses the `AnalysisContextSummary` component and presents the overview in
a collapsible panel. Older records or analyses without a saved snapshot may not
have an overview.

### Persistence and configuration

The full pack and `analysis_context_pack_summary` are not written into the
history snapshot. The separately rendered public overview may be stored at the
top level of `analysis_history.context_snapshot` alongside existing diagnostic
and analysis context data.

Successful analyses save the available context snapshot automatically, including
enhanced context, market-phase summaries and diagnostics. The former
`SAVE_CONTEXT_SNAPSHOT` setting no longer disables persistence, and
`--no-context-snapshot` is no longer supported. Existing records are not changed.
Snapshot storage remains subject to successful database writes.

No database migration is required for the pack overview. Older snapshots without
the overview or newer data-quality fields remain readable; absent values are
returned as empty or optional fields.

### Related contracts and compatibility

- `analysis_history.context_snapshot.enhanced_context.date` is still consumed
  when the backtest service parses an analysis date. Preserve this legacy
  location unless a migration updates its readers.
- Alert evaluation statuses such as `triggered`, `skipped`, `degraded`, and
  `failed` describe rule evaluation/recording, not input quality. See the
  [alert guide](#alert-center).
- Notification statuses such as `sent`, `no_channel`, and delivery failures
  describe notification outcomes, not input quality. See the
  [notification guide](#email-notifications).
- The separate daily market context feature can add a low-sensitivity summary
  and apply decision guardrails. It is not a pack block and can be disabled
  independently with `DAILY_MARKET_CONTEXT_ENABLED`.

### Privacy and safe serialization

The complete pack can contain raw analysis values, including quote, technical,
chip, fundamental, and news inputs. Do not expose the full pack or its
`items.value` fields through APIs, Web views, notifications, or logs. Use the
public overview renderer for client-facing summaries.

`AnalysisContextPack.to_safe_dict()` is an internal helper that redacts
sensitive mapping keys recursively. It is not a general secret scanner: it does
not inspect arbitrary string contents or scrub URLs by pattern. Never use it as
a substitute for the public overview projection or for safe handling of
credentials.

### Source map

| Area | Current source |
| --- | --- |
| Pack schema and status enum | [`ai_stock/schemas/analysis_context_pack.py`](../../ai_stock/schemas/analysis_context_pack.py) |
| Artifact assembly and quality scoring | [`ai_stock/services/analysis_context_builder.py`](../../ai_stock/services/analysis_context_builder.py) |
| Prompt-summary formatting | [`ai_stock/analysis_context_pack_prompt.py`](../../ai_stock/analysis_context_pack_prompt.py) |
| Public overview and snapshot sanitization | [`ai_stock/analysis_context_pack_overview.py`](../../ai_stock/analysis_context_pack_overview.py) |
| Pipeline integration | [`ai_stock/core/pipeline.py`](../../ai_stock/core/pipeline.py) |
| History and analysis API projection | [`ai_stock_api/v1/endpoints/history.py`](../../ai_stock_api/v1/endpoints/history.py), [`ai_stock_api/v1/endpoints/analysis.py`](../../ai_stock_api/v1/endpoints/analysis.py), [`ai_stock_api/v1/schemas/history.py`](../../ai_stock_api/v1/schemas/history.py) |
| Web report overview | [`apps/dsa-web/src/components/report/AnalysisContextSummary.tsx`](src/components/report/AnalysisContextSummary.tsx) |
| Backtest date compatibility | [`ai_stock/repositories/backtest_repo.py`](../../ai_stock/repositories/backtest_repo.py) |

The focused contract tests are under `tests/unit/analyzer/`, including tests
for the schema, builder, prompt renderer, and public overview.
