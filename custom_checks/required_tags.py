from typing import Any, Dict, List

from checkov.common.models.enums import CheckCategories, CheckResult
from checkov.terraform.checks.resource.base_resource_check import BaseResourceCheck

REQUIRED_TAGS = {"Owner", "Environment"}


class RequiredTags(BaseResourceCheck):
    def __init__(self):
        name = "Ensure taggable resources carry Owner and Environment tags"
        check_id = "CKV_CUSTOM_2"
        supported_resources = [
            "aws_instance",
            "aws_db_instance",
            "aws_s3_bucket",
            "aws_vpc",
            "aws_subnet",
            "aws_security_group",
        ]
        categories = [CheckCategories.CONVENTION]
        super().__init__(name=name, id=check_id, categories=categories, supported_resources=supported_resources)

    def scan_resource_conf(self, conf: Dict[str, List[Any]]) -> CheckResult:
        tags = conf.get("tags")
        if not tags or not isinstance(tags[0], dict):
            self.details = [f"Missing required tags: {', '.join(sorted(REQUIRED_TAGS))}"]
            return CheckResult.FAILED

        present = {k for k, v in tags[0].items() if v not in (None, "")}
        missing = REQUIRED_TAGS - present
        if missing:
            self.details = [f"Missing required tags: {', '.join(sorted(missing))}"]
            return CheckResult.FAILED
        return CheckResult.PASSED


check = RequiredTags()
