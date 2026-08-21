from typing import Any, Dict, List

from checkov.common.models.enums import CheckCategories, CheckResult
from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck

OPEN_CIDRS = {"0.0.0.0/0", "::/0"}


class NoOpenEgress(BaseResourceCheck):
    def __init__(self):
        name = "Ensure security groups do not allow unrestricted egress to the internet"
        check_id = "CKV_CUSTOM_5"
        supported_resources = [
            "aws_security_group",
            "aws_security_group_rule",
        ]
        categories = [CheckCategories.NETWORKING]
        super().__init__(name=name, id=check_id, categories=categories, supported_resources=supported_resources)

    def _blocks_are_open(self, blocks: List[Any]) -> bool:
        for block in blocks:
            if not isinstance(block, dict):
                continue
            cidrs = block.get("cidr_blocks") or []
            ipv6 = block.get("ipv6_cidr_blocks") or []
            if isinstance(cidrs, list) and cidrs and isinstance(cidrs[0], list):
                cidrs = cidrs[0]
            if isinstance(ipv6, list) and ipv6 and isinstance(ipv6[0], list):
                ipv6 = ipv6[0]
            if OPEN_CIDRS & set(cidrs) or OPEN_CIDRS & set(ipv6):
                return True
        return False

    def scan_resource_conf(self, conf: Dict[str, List[Any]]) -> CheckResult:
        # aws_security_group_rule: a standalone rule with type = "egress"
        rule_type = conf.get("type")
        if rule_type and rule_type[0] == "egress":
            if self._blocks_are_open([conf]):
                self.details = ["Egress rule allows traffic to 0.0.0.0/0"]
                return CheckResult.FAILED
            return CheckResult.PASSED

        # aws_security_group: inline egress blocks
        egress = conf.get("egress") or []
        if self._blocks_are_open(egress):
            self.details = ["Security group has an egress rule open to 0.0.0.0/0"]
            return CheckResult.FAILED
        return CheckResult.PASSED


check = NoOpenEgress()
