"""Deterministic A01/A02 departmental routing policy preview endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_department_service
from app.auth.dependencies import require_capability
from app.auth.types import AuthenticatedPrincipal
from app.core.exceptions import ForbiddenError
from app.schemas.common import RoleScope
from app.schemas.routing import (
    DepartmentRoutingEvaluateRequest,
    DepartmentRoutingEvaluateResponse,
)
from app.services.department_service import DepartmentService
from app.services.routing_policy import DepartmentalRoutingPolicyService

router = APIRouter(prefix="/routing", tags=["routing-policy"])


@router.post(
    "/evaluate",
    response_model=DepartmentRoutingEvaluateResponse,
    summary="Evaluate deterministic A01/A02 departmental notification routing policy (no auto-deployment)",
)
def evaluate_department_routing_policy(
    payload: DepartmentRoutingEvaluateRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("routing:evaluate")),
    department_service: DepartmentService = Depends(get_department_service),
) -> DepartmentRoutingEvaluateResponse:
    if (
        principal.scope == RoleScope.DEPARTMENT
        and payload.requesting_department_code is not None
        and principal.department_code is not None
        and payload.requesting_department_code.strip() != principal.department_code
    ):
        raise ForbiddenError(
            "Departmental users cannot evaluate assistance routing on behalf of another department."
        )

    active_departments = department_service.list_departments(
        active_only=True, limit=100, offset=0
    ).items
    policy_service = DepartmentalRoutingPolicyService()
    return policy_service.evaluate(payload, active_departments=active_departments)
