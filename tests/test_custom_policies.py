"""Each custom policy must fire on the fail fixture and stay silent on the pass fixture."""
from pathlib import Path

import pytest
from checkov.runner_filter import RunnerFilter
from checkov.terraform.runner import Runner

REPO_ROOT = Path(__file__).resolve().parents[1]
CUSTOM_CHECKS_DIR = str(REPO_ROOT / "custom_checks")
FIXTURES = REPO_ROOT / "tests" / "fixtures"

CUSTOM_CHECK_IDS = [
    "CKV_CUSTOM_1",
    "CKV_CUSTOM_2",
    "CKV_CUSTOM_5",
    "CKV_CUSTOM_6",
]


def run_checkov(fixture_dir: Path):
    """Run only our custom checks against a fixture directory."""
    report = Runner().run(
        root_folder=str(fixture_dir),
        external_checks_dir=[CUSTOM_CHECKS_DIR],
        runner_filter=RunnerFilter(checks=CUSTOM_CHECK_IDS),
    )
    if isinstance(report, list):
        report = report[0]
    return report


@pytest.fixture(scope="module")
def fail_report():
    return run_checkov(FIXTURES / "fail")


@pytest.fixture(scope="module")
def pass_report():
    return run_checkov(FIXTURES / "pass")


@pytest.mark.parametrize("check_id", CUSTOM_CHECK_IDS)
def test_policy_fires_on_bad_terraform(fail_report, check_id):
    fired = {c.check_id for c in fail_report.failed_checks}
    assert check_id in fired, f"{check_id} did not flag the fail fixture"


@pytest.mark.parametrize("check_id", CUSTOM_CHECK_IDS)
def test_policy_silent_on_good_terraform(pass_report, check_id):
    fired = {c.check_id for c in pass_report.failed_checks}
    assert check_id not in fired, f"{check_id} false-positived on the pass fixture"
