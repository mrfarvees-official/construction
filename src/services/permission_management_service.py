"""Manage permission policies and their user friendly condition expressions."""

from __future__ import annotations

import json
import re
from typing import Any

from src.services.audit_log_service import AuditLogService
from src.services.auth_service import AuthenticatedUser
from src.services.authorization_service import AuthorizationService
from src.services.data_controller import DataController

_MANAGERS = frozenset({"admin", "system_developer"})
_RESOURCES = {
    "dashboard": "Dashboard",
    "projects": "Projects",
    "customers": "Customers",
    "worklocations": "Worklocations",
    "work_orders": "Work orders",
    "schedule": "Schedule",
    "team": "Team",
    "reports": "Reports",
    "users": "Users",
    "roles": "Roles",
    "policies": "Permissions",
    "company_profiles": "Company information",
    "settings": "Settings",
}
_ACTIONS = {
    "view": "View",
    "create": "Create",
    "update": "Update",
    "delete": "Delete",
    "restore": "Restore",
    "print": "Print",
    "import": "Import",
    "export": "Export",
    "login": "Sign in",
}
_CONDITION_OPTIONS: dict[str, tuple[str, list[tuple[str, Any]]]] = {
    "Account status": (
        "account_active",
        [("Active", True), ("Suspended", False)],
    ),
    "Project status": (
        "project_status",
        [(label, label.casefold().replace(" ", "_")) for label in ("Planning", "Active", "On hold", "Completed", "Cancelled")],
    ),
    "Work order status": (
        "work_order_status",
        [(label, label.casefold().replace(" ", "_")) for label in ("Draft", "Open", "In progress", "Completed", "Cancelled")],
    ),
    "Assignment": (
        "assigned_to_current_user",
        [("Assigned to the signed-in user", True), ("Assigned to someone else", False)],
    ),
}


class PermissionManagementService:
    def __init__(
        self,
        data: DataController,
        audit: AuditLogService,
        authorization: AuthorizationService,
    ) -> None:
        self.data = data
        self.audit = audit
        self.authorization = authorization

    def list_subjects(self, actor: AuthenticatedUser) -> list[dict[str, Any]]:
        self._require(actor, "view")
        result = []
        for role in self.data.list("subjects", {"subject_type": "role"}):
            if role.get("enabled", True):
                result.append(
                    {
                        "type": "role",
                        "key": role["subject_key"],
                        "label": f"Group · {role['subject_key'].replace('_', ' ').title()}",
                    }
                )
        for user in self.data.list("users"):
            result.append(
                {
                    "type": "user",
                    "key": str(user["id"]),
                    "label": f"Person · {user['full_name']} ({user['email']})",
                }
            )
        return result

    def list_policies(
        self, actor: AuthenticatedUser, subject_type: str, subject_key: str
    ) -> list[dict[str, Any]]:
        self._require(actor, "view")
        subject = self._find_subject(subject_type, subject_key)
        if subject is None:
            return []
        conditions = self.data.list("conditions")
        by_policy: dict[int, list[dict[str, Any]]] = {}
        for condition in conditions:
            by_policy.setdefault(condition["policy_id"], []).append(condition)
        result = []
        for policy in self.data.list("policies", {"subject_id": subject["id"]}):
            policy_conditions = by_policy.get(policy["id"], [])
            condition_forms = [self._decode_condition(row["expression"]) for row in policy_conditions]
            result.append(
                {
                    **policy,
                    "conditions": policy_conditions,
                    "condition_forms": condition_forms,
                    "condition_summary": self._condition_summary(condition_forms),
                    "editable_conditions": all(form is not None for form in condition_forms),
                }
            )
        return result

    def save_policy(
        self,
        actor: AuthenticatedUser,
        subject_type: str,
        subject_key: str,
        resource_key: str,
        action_key: str,
        effect: str,
        conditions: list[dict[str, str]],
        policy_id: int | None = None,
    ) -> dict[str, Any]:
        self._validate_policy_values(resource_key, action_key, effect, conditions)
        action = "update" if policy_id is not None else "create"
        with self.audit.track(
            resource="policies",
            action=action,
            record_id=policy_id,
            actor_id=actor.id,
            metadata={"subject_type": subject_type},
        ) as event:
            self._require(actor, action)
            subject = self._resolve_subject(subject_type, subject_key)
            if subject is None:
                raise ValueError("The selected person or group no longer exists.")
            values = {
                "subject_id": subject["id"],
                "resource_key": resource_key,
                "action_key": action_key,
                "effect": effect,
                "enabled": True,
            }
            if policy_id is None:
                policy = self.data.create("policies", values)
            else:
                policy = self.data.get("policies", policy_id)
                if policy is None or policy.get("subject_id") != subject["id"]:
                    raise ValueError("The selected permission no longer exists.")
                event.before = self._snapshot(policy, self._policy_conditions(policy_id))
                policy = self.data.update("policies", policy_id, values)
                if policy is None:
                    raise ValueError("The permission could not be updated.")
                for old_condition in self.data.list("conditions", {"policy_id": policy_id}):
                    self.data.delete("conditions", old_condition["id"])
            saved_conditions = []
            for item in conditions:
                expression = self._compile_condition(item)
                saved_conditions.append(
                    self.data.create(
                        "conditions",
                        {"policy_id": policy["id"], "language": "cel", "expression": expression},
                    )
                )
            event.record_id = str(policy["id"])
            event.after = self._snapshot(policy, saved_conditions)
        return {**policy, "conditions": saved_conditions}

    def withdraw_policy(self, actor: AuthenticatedUser, policy_id: int) -> None:
        with self.audit.track(
            resource="policies", action="delete", record_id=policy_id, actor_id=actor.id
        ) as event:
            self._require(actor, "delete")
            policy = self.data.get("policies", policy_id)
            if policy is None:
                raise ValueError("The selected permission no longer exists.")
            subject = self.data.get("subjects", policy["subject_id"])
            if subject is None:
                raise ValueError("The selected permission has no subject.")
            if subject["subject_type"] == "role" and subject["subject_key"] in _MANAGERS:
                raise ValueError("Built-in administrator permissions are protected.")
            conditions = self._policy_conditions(policy_id)
            event.before = self._snapshot(policy, conditions)
            for condition in conditions:
                self.data.delete("conditions", condition["id"])
            if not self.data.delete("policies", policy_id):
                raise ValueError("The permission could not be withdrawn.")
            event.after = {"id": policy_id, "withdrawn": True}

    def resource_options(self) -> list[tuple[str, str]]:
        options = dict(_RESOURCES)
        for row in self.data.list("resources"):
            if row.get("enabled", True):
                options[row["resource_key"]] = row["display_name"]
        return sorted(options.items(), key=lambda item: item[1].casefold())

    @staticmethod
    def action_options() -> list[tuple[str, str]]:
        return list(_ACTIONS.items())

    @staticmethod
    def condition_options() -> dict[str, tuple[str, list[tuple[str, Any]]]]:
        return _CONDITION_OPTIONS

    def _require(self, actor: AuthenticatedUser, action: str) -> None:
        if not set(actor.roles).intersection(_MANAGERS) or not self.authorization.can(
            actor.roles, "policies", action, user_id=actor.id
        ):
            raise PermissionError("Permission management is unavailable.")

    def _find_subject(self, subject_type: str, subject_key: str) -> dict[str, Any] | None:
        matches = self.data.list(
            "subjects", {"subject_type": subject_type, "subject_key": subject_key}
        )
        return matches[0] if matches else None

    def _resolve_subject(self, subject_type: str, subject_key: str) -> dict[str, Any] | None:
        subject = self._find_subject(subject_type, subject_key)
        if subject is not None:
            return subject
        if subject_type != "user":
            return None
        user = self.data.get("users", int(subject_key))
        if user is None:
            return None
        return self.data.create(
            "subjects",
            {"subject_type": "user", "subject_key": subject_key, "enabled": True},
        )

    def _validate_policy_values(
        self,
        resource_key: str,
        action_key: str,
        effect: str,
        conditions: list[dict[str, str]],
    ) -> None:
        resource_keys = {key for key, _ in self.resource_options()}
        action_keys = {key for key, _ in _ACTIONS.items()}
        if resource_key != "*" and resource_key not in resource_keys:
            raise ValueError("Choose a listed area of the system.")
        if action_key != "*" and action_key not in action_keys:
            raise ValueError("Choose a listed activity.")
        if effect not in {"allow", "deny"}:
            raise ValueError("Choose whether to grant or block access.")
        available_fields = set(_CONDITION_OPTIONS)
        for condition in conditions:
            if condition.get("field") not in available_fields:
                raise ValueError("Choose a listed condition.")
            _, values = _CONDITION_OPTIONS[condition["field"]]
            allowed_values = {str(value) for _, value in values}
            if condition.get("value") not in allowed_values:
                raise ValueError("Choose a listed condition value.")
            if condition.get("operator") not in {"is", "is_not"}:
                raise ValueError("Choose a listed comparison.")

    @staticmethod
    def _compile_condition(condition: dict[str, str]) -> str:
        context_key, options = _CONDITION_OPTIONS[condition["field"]]
        value = next(value for _, value in options if str(value) == condition["value"])
        literal = "true" if value is True else "false" if value is False else json.dumps(value)
        operator = "==" if condition["operator"] == "is" else "!="
        return f"context.{context_key} {operator} {literal}"

    @staticmethod
    def _decode_condition(expression: str) -> dict[str, str] | None:
        for field, (context_key, options) in _CONDITION_OPTIONS.items():
            match = re.fullmatch(
                rf"context\.{re.escape(context_key)}\s*(==|!=)\s*(.+)", expression
            )
            if match is None:
                continue
            raw_value = match.group(2)
            try:
                value = {"true": True, "false": False}.get(raw_value, json.loads(raw_value))
            except (TypeError, ValueError):
                value = None
            for _, option_value in options:
                if option_value == value:
                    return {
                        "field": field,
                        "operator": "is" if match.group(1) == "==" else "is_not",
                        "value": str(option_value),
                    }
        return None

    @staticmethod
    def _condition_summary(forms: list[dict[str, str] | None]) -> str:
        if not forms:
            return "Always"
        summaries = []
        for form in forms:
            if form is None:
                summaries.append("Additional condition")
                continue
            value = next(
                (
                    label
                    for label, option_value in _CONDITION_OPTIONS[form["field"]][1]
                    if str(option_value) == form["value"]
                ),
                "Selected value",
            )
            summaries.append(
                f"{form['field']} {form['operator'].replace('_', ' ')} {value}"
            )
        return "; ".join(summaries)

    def _policy_conditions(self, policy_id: int) -> list[dict[str, Any]]:
        return self.data.list("conditions", {"policy_id": policy_id})

    @staticmethod
    def _snapshot(policy: dict[str, Any], conditions: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "id": policy["id"],
            "subject_id": policy["subject_id"],
            "resource_key": policy["resource_key"],
            "action_key": policy["action_key"],
            "effect": policy["effect"],
            "condition_count": len(conditions),
        }
