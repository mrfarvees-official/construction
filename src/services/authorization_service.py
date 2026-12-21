"""PBAC authorization checks using CEL expressions for policy conditions."""

from __future__ import annotations

from typing import Any

from src.services.data_controller import DataController


class AuthorizationService:
    """Evaluate enabled policies for role subjects; unmatched requests deny."""

    def __init__(self, data_controller: DataController) -> None:
        self.data_controller = data_controller

    def can(
        self,
        roles: tuple[str, ...] | list[str],
        resource: str,
        action: str,
        context: dict[str, Any] | None = None,
        *,
        user_id: int | None = None,
    ) -> bool:
        if not roles and user_id is None:
            return False
        role_subjects = self.data_controller.list("subjects", {"subject_type": "role"})
        role_ids = {
            row["id"] for row in role_subjects
            if row.get("subject_key") in roles and row.get("enabled", True)
        }
        subject_ids = set(role_ids)
        if user_id is not None:
            user_subjects = self.data_controller.list(
                "subjects", {"subject_type": "user", "subject_key": str(user_id)}
            )
            subject_ids.update(
                row["id"] for row in user_subjects if row.get("enabled", True)
            )
            user = self.data_controller.get("users", user_id)
            if user is None or not user.get("is_active", False):
                return False
            policy_context = dict(context or {})
            policy_context.setdefault("account_active", bool(user.get("is_active")))
            policy_context.setdefault("account_email", user.get("email", ""))
        else:
            policy_context = dict(context or {})
        if not subject_ids:
            return False
        policies = self.data_controller.list("policies")
        conditions = self.data_controller.list("conditions")
        conditions_by_policy: dict[int, list[dict[str, Any]]] = {}
        for condition in conditions:
            conditions_by_policy.setdefault(condition["policy_id"], []).append(condition)

        allowed = False
        for policy in policies:
            if not policy.get("enabled", True) or policy.get("subject_id") not in subject_ids:
                continue
            if policy.get("resource_key") not in ("*", resource):
                continue
            if policy.get("action_key") not in ("*", action):
                continue
            if not all(
                _condition_matches(c, policy_context)
                for c in conditions_by_policy.get(policy["id"], [])
            ):
                continue
            if policy.get("effect") == "deny":
                return False
            if policy.get("effect") == "allow":
                allowed = True
        return allowed


def _condition_matches(condition: dict[str, Any], context: dict[str, Any]) -> bool:
    if condition.get("language") != "cel":
        return False
    try:
        from importlib import import_module

        environment = import_module("celpy").Environment()
        ast = environment.compile(condition["expression"])
        program = environment.program(ast)
        return program.evaluate({"context": context}) == True  # noqa: E712
    except Exception:
        return False
