from app.api.deps import Principal
from app.core.errors import AppError
from app.models.assets import Asset
from app.models.enums import RoleName
from app.models.health import HealthLog
from app.models.tickets import Ticket


def is_admin(principal: Principal) -> bool:
    return principal.role == RoleName.ADMIN


def ensure_asset_editor(principal: Principal, asset: Asset) -> None:
    if is_admin(principal):
        return
    if principal.role == RoleName.FIELD_USER and asset.created_by == principal.user.id:
        return
    raise AppError(403, "FORBIDDEN", "You cannot edit this asset")


def ensure_health_log_visible(principal: Principal, log: HealthLog) -> None:
    if is_admin(principal) or log.review_status == "confirmed":
        return
    if principal.role == RoleName.FIELD_USER and log.reported_by == principal.user.id:
        return
    raise AppError(404, "NOT_FOUND", "Health log not found")


def ensure_health_log_owner(principal: Principal, log: HealthLog) -> None:
    if is_admin(principal):
        return
    if principal.role == RoleName.FIELD_USER and log.reported_by == principal.user.id:
        return
    raise AppError(403, "FORBIDDEN", "You cannot modify this health log")


def ensure_ticket_operator(principal: Principal, ticket: Ticket) -> None:
    if is_admin(principal):
        return
    if principal.role == RoleName.FIELD_USER and ticket.assigned_to == principal.user.id:
        return
    raise AppError(403, "FORBIDDEN", "You cannot operate this ticket")
