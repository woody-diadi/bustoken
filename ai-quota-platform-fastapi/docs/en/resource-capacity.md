# Resource budgets and capacity validation

[简体中文](../operations/resource-capacity.md) | **English**

Configure management, gateway, audit, audit-consumer and Poller separately. [config.py](../../app/core/config.py) defines the settings and [.env.example](../../.env.example) documents defaults.

Each HTTP worker owns its process-local pools. Sum role worker counts, main pools, overflow, gateway audit reservations, licensing admission pools and background connections, then reserve operational headroom. Licensing admission has its own bounded capacity so a saturated business pool cannot make a request wait for its own held connection.

Redis, upstream HTTP, content-safety HTTP and preparation queues also multiply by process count. Default preparation concurrency is 8, with 32 waiting and a maximum 15-second queue wait; these are not site-wide capacity or complete-stream limits.

Measure in an isolated environment with fixed hardware, workers, configuration, data, protocol, response duration and output size. Report JSON/SSE success and rejection rates, latency, CPU, memory, file descriptors, connections and pending/unknown settlement responsibility separately. Begin with a verified accounting flow, then increase concurrency and identify the actual constrained resource.

Use the [deployment guide](operations/linux-deploy.md), [health checks](health-checks.md) and [recovery guide](backup-recovery.md). Confirm pool release, queue drain and settlement after load. No fixed user capacity or unverified high-availability guarantee is promised.
