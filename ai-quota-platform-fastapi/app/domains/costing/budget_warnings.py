"""Resolve budget-specific overrides separately from the alert template's default."""

from decimal import Decimal

from sqlalchemy import select

from app.domains.alerting.models import EnterpriseAlertPolicy
from app.domains.platform.models.enterprise import Enterprise


CONFIG_KEY = "budget_warning_sources"
DEFAULT_RATIO = Decimal("0.8")


def set_source(enterprise, budget_id: int, source: str) -> None:
    """Call under the enterprise lock. Only the provenance of an ambiguous 80% needs storage."""
    config = dict(enterprise.config or {})
    config[CONFIG_KEY] = {**config.get(CONFIG_KEY, {}), str(budget_id): source}
    enterprise.config = config


def source_of(budget, config: dict | None) -> str:
    if Decimal(budget.planned_amount) == 0:
        return "zero"
    if Decimal(budget.warning_ratio) != DEFAULT_RATIO:
        return "budget"
    key = (config or {}).get(CONFIG_KEY, {}).get(str(budget.id))
    return key if key in ("template", "budget") else "unconfirmed"


def threshold(budget, config: dict | None, settings: dict) -> tuple[str, Decimal | None]:
    source = source_of(budget, config)
    if source == "zero":
        return source, None
    if source == "budget":
        return source, Decimal(budget.warning_ratio) * 100
    return source, Decimal(str(settings.get("threshold_percent", 80)))


async def warning_views(db, rows) -> dict[int, dict]:
    if not rows:
        return {}
    owner = rows[0].enterprise_id
    config = await db.scalar(select(Enterprise.config).where(Enterprise.id == owner))
    policies = (
        await db.scalars(
            select(EnterpriseAlertPolicy)
            .where(
                EnterpriseAlertPolicy.enterprise_id == owner,
                EnterpriseAlertPolicy.enabled.is_(True),
                EnterpriseAlertPolicy.deleted_at.is_(None),
                EnterpriseAlertPolicy.scenario_code == "financial_budget_threshold",
            )
            .order_by(EnterpriseAlertPolicy.id)
        )
    ).all()
    result = {}
    for budget in rows:
        rules = []
        for policy in policies:
            settings = policy.settings or {}
            if budget.scope_type not in settings.get("scope_types", ("enterprise", "department", "project")):
                continue
            source, percent = threshold(budget, config, settings)
            rules.append(
                {
                    "policy": policy.name,
                    "threshold_percent": str(percent) if percent is not None else None,
                    "operator": "gt" if source == "zero" else settings.get("operator", "gte"),
                }
            )
        result[budget.id] = {"warning_source": source_of(budget, config), "effective_warnings": rules}
    return result
