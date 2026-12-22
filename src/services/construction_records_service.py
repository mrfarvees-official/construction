"""Tenant scoped, audited CRUD for customer, location, and project records."""

from src.services.audit_log_service import AuditLogService
from src.services.auth_service import AuthenticatedUser
from src.services.authorization_service import AuthorizationService
from src.services.data_controller import DataController


class ConstructionRecordsService:
    RESOURCES = {"customers", "worklocations", "projects"}

    def __init__(self, data: DataController, audit: AuditLogService, authorization: AuthorizationService) -> None:
        self.data = data
        self.audit = audit
        self.authorization = authorization

    def list(self, actor: AuthenticatedUser, resource: str) -> list[dict]:
        self._check(actor, resource, "view")
        rows = self.data.list(resource)
        if resource == "projects":
            customers = {row["id"]: row["full_name"] for row in self.data.list("customers")}
            locations = {row["id"]: row["address_line1"] for row in self.data.list("worklocations")}
            for row in rows:
                row["customer_name"] = customers.get(row["customer_id"], "")
                row["location_label"] = locations.get(row["worklocation_id"], "")
        return rows

    def save(self, actor: AuthenticatedUser, resource: str, record_id: int | None, values: dict) -> None:
        action = "update" if record_id is not None else "create"
        self._check(actor, resource, action)
        if resource == "projects":
            for table, key in (("customers", "customer_id"), ("worklocations", "worklocation_id")):
                if self.data.get(table, values[key]) is None:
                    raise ValueError("Choose a customer and worklocation in this company.")
        before = self.data.get(resource, record_id) if record_id is not None else None
        with self.audit.track(resource=resource, action=action, record_id=record_id, actor_id=actor.id, before=before) as event:
            if record_id is None:
                after = self.data.create(resource, values)
                event.record_id = str(after["id"])
            else:
                after = self.data.update(resource, record_id, values)
                if after is None:
                    raise LookupError("Record is no longer available.")
            event.after = after

    def delete(self, actor: AuthenticatedUser, resource: str, record_id: int) -> None:
        self._check(actor, resource, "delete")
        before = self.data.get(resource, record_id)
        with self.audit.track(resource=resource, action="delete", record_id=record_id, actor_id=actor.id, before=before) as event:
            if not self.data.delete(resource, record_id):
                raise LookupError("Record is no longer available.")

    def _check(self, actor: AuthenticatedUser, resource: str, action: str) -> None:
        if resource not in self.RESOURCES:
            raise ValueError("Unknown business resource.")
        if not self.authorization.can(actor.roles, resource, action, user_id=actor.id):
            raise PermissionError(f"You do not have permission to {action} {resource}.")
