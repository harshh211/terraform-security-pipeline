import json
from typing import Any, Dict, List

from checkov.common.models.enums import CheckCategories, CheckResult
from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck


class IamRequiresCondition(BaseResourceCheck):
    def __init__(self):
        name = "Ensure Allow statements granting broad access are scoped by a Condition"
        check_id = "CKV_CUSTOM_6"
        supported_resources = [
            "aws_iam_policy",
            "aws_iam_role_policy",
            "aws_iam_user_policy",
            "aws_iam_group_policy",
        ]
        categories = [CheckCategories.IAM]
        super().__init__(name=name, id=check_id, categories=categories, supported_resources=supported_resources)

    @staticmethod
    def _as_list(value: Any) -> List[Any]:
        if value is None:
            return []
        return value if isinstance(value, list) else [value]

    def scan_resource_conf(self, conf: Dict[str, List[Any]]) -> CheckResult:
        policy = conf.get("policy")
        if not policy:
            return CheckResult.PASSED

        raw = policy[0]
        if isinstance(raw, dict):
            # jsonencode({...}) — Checkov already evaluated it into a dict.
            document = raw
        elif isinstance(raw, str):
            try:
                document = json.loads(raw)
            except (ValueError, TypeError):
                # Rendered by a variable or data source — nothing to inspect.
                return CheckResult.PASSED
        else:
            return CheckResult.PASSED

        for statement in self._as_list(document.get("Statement")):
            if not isinstance(statement, dict):
                continue
            if statement.get("Effect") != "Allow":
                continue
            if statement.get("Condition"):
                continue

            resources = self._as_list(statement.get("Resource"))
            actions = self._as_list(statement.get("Action"))
            broad = "*" in resources or any(
                isinstance(a, str) and a.endswith("*") for a in actions
            )
            if broad:
                self.details = [
                    "Allow statement grants wildcard access with no Condition block"
                ]
                return CheckResult.FAILED

        return CheckResult.PASSED


check = IamRequiresCondition()
