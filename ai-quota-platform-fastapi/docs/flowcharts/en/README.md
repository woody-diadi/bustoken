# Bustoken Python runtime flowcharts

[简体中文](../README.md) | **English**

Five topics explain the current **1.12.10** implementation. Each English chapter has four Mermaid diagrams and source references. Chinese and English diagrams describe the same business boundaries; layout is adapted for readable labels.

| Topic | Contents |
| --- | --- |
| [01 System and administration](01-system-and-administration.md) | Five roles, startup, login and authorization |
| [02 Gateway and safety](02-gateway-and-safety.md) | Input queues, admission, safety and SSE ownership |
| [03 Supply and routing](03-supply-and-routing.md) | Workspace, frozen candidates, quota observation and subscriptions |
| [04 Accounting and responsibility](04-accounting-and-responsibility.md) | Independent ledgers, settlement and transaction locks |
| [05 Background and operations](05-background-and-operations.md) | Claims, audit spool, operational tasks and recovery |

The [offline SVG atlas](../index.html) contains the Chinese figures. These English Markdown chapters render Mermaid on GitHub. See [documentation](../../en/README.md) for installation, maintenance and generated-output commands.

## Reading boundaries

Diagrams group similar CRUD into business gates rather than exhaustively listing branches. Source availability, diagram rendering, passing business tests and actual deployment are distinct. Defaults come from public `config.py` and `.env.example`; private deployment overrides require separate verification. Preparation concurrency 8, 32 waiters and a 15-second queue limit apply per process, not per site or complete stream.

Native provider observations, internal QUOTA-EQ and actual money are independent. Disconnects or missing usage do not prove zero consumption. Unknown liabilities persist; recovery must not dispatch or account twice. Output validation is disabled. Standalone scheduler machinery does not prove integration into the production path.

Normal updates require a verified five-role 1.12.10+ baseline and preserve data, Redis, logs and private configuration. Fresh installations use current full/seed on empty databases. Data reset is separate and destructive.

## Maintenance

Check source behavior before editing either language. Keep technical facts synchronized, then regenerate the offline atlas with its locked renderer and dependencies:

```bash
# Run in docs/flowcharts; no application/database is started.
node render.mjs
node render.mjs --check
```

`FLOWCHART_BROWSER` selects the browser executable. The atlas works offline without a CDN. Documentation checks do not establish production or business acceptance.
