# DevSecOps Terraform Security Pipeline

![Security Scan](https://github.com/harshh211/terraform-security-pipeline/actions/workflows/security-scan.yml/badge.svg)

Shift-left security for AWS infrastructure-as-code: Terraform scanned automatically
by Checkov, tfsec, Trivy, and gitleaks, enforced by a GitHub Actions policy gate
that blocks insecure infrastructure before it can ever be deployed — plus a
unit-tested library of custom Checkov policies covering gaps none of the four
off-the-shelf tools close.

**Result: started at 45 failed security checks across the infrastructure.
Ended at 0.** Every finding was either fixed or is documented with a reasoned
justification in [`docs/findings.md`](docs/findings.md).

> **Note:** `terraform apply` is never run in this project. Everything here is
> static analysis against Terraform source — the pipeline reads the files,
> never deploys them.

## Why this project exists

Most of my other security work — [nhi-escalation-scanner](https://github.com/harshh211/nhi-escalation-scanner),
[Home-SOC-Lab](https://github.com/harshh211/Home-SOC-Lab), [AD-Attack-Defense-Lab](https://github.com/harshh211/AD-Attack-Defense-Lab) —
is offensive or detective: finding a live misconfiguration, or catching an
attack after it happens. This project is preventive and automated instead:
it stops insecure infrastructure from ever being deployed, with no human
running a scanner by hand. That's the "shift-left" half of security
engineering the rest of my portfolio didn't cover yet.

## Architecture

```
Terraform source (.tf files)
        │
        ├──► Checkov ──┬─► policy gate (blocks the build on critical/high findings)
        │              └─► full scan ──► SARIF ──► GitHub Code Scanning
        ├──► tfsec ──────► report-only ──► SARIF ──► GitHub Code Scanning
        ├──► Trivy ──────► config + secret scanning (local, comparison)
        └──► gitleaks ───► secret scanning (local, comparison)
        │
   GitHub Actions
   (runs on every push / PR to main)
        │
        ├──► pull requests only: delta scan (base vs head) ──► PR comment
        └──► custom policy unit tests (pytest)
```

## What's actually built

A realistic small AWS environment, entirely in Terraform:

- **Networking** — VPC, subnet, security group (HTTPS-only, scoped to the
  internal network), locked-down default security group, VPC Flow Logs to a
  KMS-encrypted CloudWatch log group
- **Compute** — EC2 instance (IMDSv2 required, encrypted EBS, private,
  instance profile attached, detailed monitoring), RDS MySQL (private,
  encrypted, Multi-AZ, IAM auth, deletion protection, CloudWatch log exports,
  enhanced monitoring)
- **Storage** — primary S3 bucket (KMS encryption, versioning, lifecycle
  rules, event notifications, access logging, cross-region replication),
  plus a log-delivery bucket and a replication target bucket, each held to
  the same security bar as the primary bucket
- **IAM** — every role and policy scoped to least privilege; the CI
  deployment role's trust policy is scoped to one named principal rather
  than the AWS account root

## The pipeline

[`.github/workflows/security-scan.yml`](.github/workflows/security-scan.yml)
runs on every push and pull request to `main`:

- **Checkov** runs as a hard policy gate. It enforces an explicit allowlist
  of check IDs covering public exposure (open SSH/RDP, public S3/RDS),
  privilege escalation and wildcard IAM policies, and the custom hardcoded-
  secret check below. A build fails if any of these trip — nothing else in
  the check suite blocks the build, which keeps the gate meaningful instead
  of noisy.
- **tfsec** runs in report-only mode for comparison, so both tools' output is
  visible without duplicating the enforcement.
- **Code Scanning integration** — both tools emit SARIF, uploaded under
  separate categories so neither overwrites the other. Findings land in the
  repo's Security tab and as inline annotations on the exact lines of a pull
  request diff. Reporting covers the full check suite; the gate stays narrow.
- **PR delta scan** — on pull requests only, Checkov runs twice (once against
  the base commit, once against the head) and
  [`scripts/delta_scan.py`](scripts/delta_scan.py) diffs the two reports,
  posting new vs. fixed findings as a PR comment. A gate that re-reports every
  pre-existing finding on every PR gets ignored; one that reports only what
  *this change* introduced gets read. Validated end-to-end in
  [PR #2](https://github.com/harshh211/terraform-security-pipeline/pull/2),
  where a deliberately insecure S3 bucket produced a clean
  `Base: 0 findings · Head: 11 findings` delta before being removed.
- **Custom policy unit tests** — the pytest suite below runs on every push and
  pull request.

The gate went from failing on an intentionally insecure `main` branch to
passing after remediation — visible directly in the [Actions history](https://github.com/harshh211/terraform-security-pipeline/actions).

## Multi-tool comparison

Checkov, tfsec, and Trivy all statically analyze the same Terraform and
overlap heavily on the obvious issues (open ports, public storage, missing
encryption). Where they're actually useful side by side:

| Finding | Checkov | tfsec | Trivy |
|---|---|---|---|
| S3 default (AWS-managed) encryption | Sufficient (pass) | Requires explicit config (fail) | Requires explicit config (fail) |

Same infrastructure, different built-in opinions about what "encrypted"
means — not a bug in either tool, a real baseline disagreement worth
knowing about before you trust any single scanner's "clean" result.

## The secrets-scan gap (and why the policy library exists)

`compute.tf` originally had a hardcoded RDS password. Three purpose-built
secret-detection tools were run against it — and every one missed it, for a
different reason:

| Tool | Result | Why |
|---|---|---|
| Checkov (secrets engine) | Scanned, 0 findings | No pattern matched a plain, human-readable password |
| Trivy (secret scanner) | 0 findings | Doesn't treat `.tf` as a scannable file type by default |
| gitleaks | Scanned the file, 0 findings | Default rules target API-key-shaped or high-entropy strings — a dictionary-style password like `SuperSecret123!` matches neither |

Pattern- and entropy-based secret scanning is strong against machine-generated
credentials and weak against human-chosen ones. That gap is what motivated
[`custom_checks/no_hardcoded_sensitive_values.py`](custom_checks/no_hardcoded_sensitive_values.py)
(**`CKV_CUSTOM_1`**) — a Checkov policy that flags a hardcoded literal on
*any* attribute whose name looks sensitive (`password`, `secret`, `token`,
`api_key`), regardless of what the value looks like. Detection by attribute
name instead of value shape closes the exact hole the other three shared.

That check was the start of a small policy library. Three more followed, each
covering something the off-the-shelf rules don't:

| ID | Policy | Why it's custom |
|---|---|---|
| `CKV_CUSTOM_1` | No hardcoded literals on sensitive-named attributes | Detects by attribute name, not value shape — catches human-chosen passwords that entropy-based scanners miss |
| `CKV_CUSTOM_2` | Taggable resources carry `Owner` and `Environment` | Tag schemas are org-specific; no built-in check knows yours. Empty-string tags count as missing |
| `CKV_CUSTOM_5` | No security group egress to `0.0.0.0/0` | Built-in checks are strict on ingress and lenient on egress — but egress is how data leaves and how C2 beacons out |
| `CKV_CUSTOM_6` | Wildcard IAM `Allow` statements must carry a `Condition` | Fires only when a statement is both `Allow` *and* wildcard-scoped, so it stays high-signal instead of flagging every narrow policy |

All four are wired directly into the CI pipeline, not just run locally.

## Testing the policies

A policy that silently passes is worse than no policy — it produces a green
build and false confidence. So every custom check is unit-tested:
[`tests/test_custom_policies.py`](tests/test_custom_policies.py) runs the real
Checkov engine over a
[deliberately insecure fixture](tests/fixtures/fail/main.tf) and a
[correctly written one](tests/fixtures/pass/main.tf), asserting that each check
fires on the first and stays silent on the second. Eight tests: four policies ×
two directions. The false-positive half matters as much as the detection half.

The suite runs in CI on every push and pull request, and it has already earned
its keep twice:

- **CKV_CUSTOM_6 silently passed on `jsonencode` policies.** The check assumed
  an IAM policy document arrives as a JSON string, but Checkov evaluates
  `jsonencode({...})` at parse time and hands the check a dict — so it hit the
  type guard and returned PASSED without inspecting anything. Plenty of real
  Terraform uses `jsonencode`, so this was a live gap, not a fixture artifact.
- **`self.details` produced schema-invalid SARIF.** Checkov renders `details`
  into a SARIF `attachments` entry without the `artifactLocation` and
  object-typed `description` the spec requires, so GitHub rejected the entire
  upload. Caught by CI, not by local testing.

Run them locally with `python -m pytest tests/ -v`.

## Repository structure

```
terraform/          Infrastructure — network, compute, IAM, S3, variables
custom_checks/      Custom Checkov policy library (CKV_CUSTOM_1, 2, 5, 6)
tests/              pytest suite + pass/fail Terraform fixtures
scripts/            delta_scan.py — diffs two Checkov JSON reports
.github/workflows/  CI pipeline definition
docs/findings.md    Full scan history: every finding, every fix, with reasoning
```

## Running it locally

```bash
brew install hashicorp/tap/terraform
pip3 install checkov pytest

terraform -chdir=terraform init
checkov -d terraform --external-checks-dir custom_checks
python3 -m pytest tests/ -v
```

No AWS account or credentials required — everything here is static analysis.

## Stack

Terraform · Checkov · tfsec · Trivy · gitleaks · GitHub Actions · pytest · SARIF / GitHub Code Scanning