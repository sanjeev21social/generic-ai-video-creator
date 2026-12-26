"""Zero-cost policy enforcement and CostRecord persistence."""

from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.models import CostRecord, Project
from backend.providers.interfaces import BaseProvider, CostEstimate


class PaidProviderDisabledError(RuntimeError):
    """Raised whenever a paid provider call is blocked by zero-cost or budget rules."""


class ZeroCostGuard:
    """Central gate preventing silent or unauthorized paid provider calls."""

    def __init__(self, session: Session | None = None) -> None:
        self.session = session
        self.settings = get_settings()

    def authorize(
        self,
        provider: BaseProvider,
        estimate: CostEstimate | None = None,
        project: Project | None = None,
        user_approved: bool = False,
        spent_usd: float = 0.0,
    ) -> None:
        """Block paid execution unless explicitly enabled, approved, and within budget."""
        if provider.execution_mode != "paid":
            return

        if not self.settings.paid_allowed:
            raise PaidProviderDisabledError(
                f"Paid provider '{provider.provider_name}' is blocked: "
                "PAID_PROVIDERS_ENABLED=false / Zero-Cost Mode is active. "
                "No silent fallback to paid providers is allowed."
            )

        if project is not None and project.zero_cost_mode:
            raise PaidProviderDisabledError(
                f"Paid provider '{provider.provider_name}' is blocked for project '{project.name}' "
                "because project zero_cost_mode is enabled."
            )

        if not user_approved and self.settings.require_paid_approval:
            raise PaidProviderDisabledError(
                f"Explicit user approval is required before calling paid provider "
                f"'{provider.provider_name}'."
            )

        budget = project.budget_usd if project is not None else self.settings.max_budget_usd
        est_cost = estimate.estimated_usd if estimate is not None else 0.0
        if spent_usd + est_cost > budget:
            raise PaidProviderDisabledError(
                f"Budget exceeded for '{provider.provider_name}': "
                f"spent ${spent_usd:.4f} + est ${est_cost:.4f} > limit ${budget:.4f}."
            )

    def record_usage(
        self,
        project_id: str,
        job_id: str | None,
        provider: BaseProvider,
        operation: str,
        model_name: str = "",
        units: float = 0.0,
        estimated_usd: float = 0.0,
        actual_usd: float = 0.0,
        user_approved: bool = True,
    ) -> CostRecord | None:
        """Persist provider execution cost metadata if a DB session is attached."""
        if self.session is None:
            return None
        record = CostRecord(
            project_id=project_id,
            job_id=job_id,
            provider_name=provider.provider_name,
            model_name=model_name,
            execution_mode=provider.execution_mode,
            operation=operation,
            units=units,
            estimated_usd=0.0 if provider.execution_mode != "paid" else estimated_usd,
            actual_usd=0.0 if provider.execution_mode != "paid" else actual_usd,
            user_approved=user_approved,
        )
        self.session.add(record)
        self.session.commit()
        return record
