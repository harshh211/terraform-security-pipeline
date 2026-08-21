# DevSecOps Terraform Security Pipeline

![Security Scan](https://github.com/harshh211/terraform-security-pipeline/actions/workflows/security-scan.yml/badge.svg)

Shift-left security for AWS infrastructure-as-code: Terraform scanned automatically
by Checkov, tfsec, Trivy, and gitleaks, enforced by a GitHub Actions policy gate
that blocks insecure infrastructure before it can ever be deployed — plus a
unit-tested library of custom Checkov policies covering gaps none of the four
off-the-shelf tools close, PR delta scanning so reviewers see only what a change
introduced, and SARIF integration so every finding lands inline on the diff.

**Result: started at 45 failed security checks across the infrastructure.
Ended at 0.** Every finding was either fixed or is documented with a reasoned
justification in [`docs/findings.md`](docs/findings.md). The policy library
added later surfaced 9 further findings against the same infrastructure —
8 missing-tag findings and one open-egress rule — all resolved the same way:
fixed, or accepted and documented. The repository currently sits at **0 open
Code Scanning alerts.**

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

- **Networking** — VPC, subnet, security group (HTTPS-only outbound, restricted
  inbound), locked-down default security group, VPC Flow Logs to a
  KMS-encrypted CloudWatch log group
- **Compute** — EC2 instance (IMDSv2 required, encrypted EBS, private,
  instance profile attached, detailed monitoring), RDS MySQL (private,
  encrypted, Multi-AZ, IAM auth, deletion protection, 7-day backup retention,
  CloudWatch log exports, enhanced monitoring)
- **Storage** — primary S3 bucket (KMS encryption, versioning, lifecycle
  rules, event notifications, access logging, cross-region replication),
  plus a log-delivery bucket and a replication target bucket, each held to
  the same security bar as the primary bucket — including the log bucket's
  own access logging
- **IAM** — every role and policy scoped to least privilege; the CI
  deployment role's trust policy is scoped to one named principal rather
  than the AWS account root
- **Tagging** — every taggable resource carries `Owner` and `Environment`,
  defined once via a shared `common_tags` variable

## The pipeline

[`.github/workflows/security-scan.yml`](.github/workflows/security-scan.yml)
runs on every push and pull request to `main`:

- **Checkov** runs as a hard policy gate. It enforces an explicit allowlist
  of check IDs covering public exposure (open SSH/RDP, public S3/RDS),
  privilege escalation and wildcard IAM policies, and the custom checks
  described below. A build fails if any of these trip — nothing else in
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
  *this change* introduced gets read. Validated end-to-end against all three
  outcomes — new findings ([PR #2](https://github.com/harshh211/terraform-security-pipeline/pull/2),
  a deliberately insecure S3 bucket producing `Base: 0 · Head: 11`), fixed
  findings (the tag remediation PR, `Base: 9 · Head: 0`), and no change
  (a docs-only PR, `Base: 0 · Head: 0`).
- **Custom policy unit tests** — the pytest suite described below runs on
  every push and pull request.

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

A second disagreement surfaced later, on IAM policy scoping: tfsec flags any
policy containing a `*` character anywhere, including inside a resource ARN
used as a naming-convention prefix (`role/ci-deploy-target-*`) or a mandatory
trailing wildcard on a dynamically-created log stream ARN. Checkov's custom
`CKV_CUSTOM_6` (below) checks whether a broad grant is actually scoped —
by `Resource`, by `Condition`, or both — rather than whether the character
`*` appears anywhere in the document. Both tfsec findings were reviewed and
dismissed as false positives with the reasoning recorded in
[`docs/findings.md`](docs/findings.md) and in GitHub's own alert history.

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

## Remediating what the policy library found

Running the new policies against the real infrastructure for the first time
surfaced 9 findings — proof the library does more than pass its own tests.

- **8 missing-tag findings** (`CKV_CUSTOM_2`) across compute, network, and S3.
  Fixed by defining a `common_tags` variable once and referencing it on every
  resource, rather than repeating literal tags eight times.
- **1 open-egress finding** (`CKV_CUSTOM_5`) on the web security group.
  Reviewed and accepted rather than fixed: the instance genuinely needs
  outbound HTTPS for SSM Agent, package updates, and AWS API calls, egress is
  already restricted to a single port and protocol, and the correct
  mitigation — VPC interface endpoints — is beyond this project's static-
  analysis scope. Documented with a `checkov:skip` comment in the Terraform,
  a full write-up in `docs/findings.md`, and a "won't fix" dismissal with
  reasoning on the GitHub alert itself.

`CKV_CUSTOM_6` passed 4 for 4 on the first run — the IAM policies were
already properly scoped from the original remediation pass.

The same pass also triaged the 6 pre-existing tfsec findings that predated
the policy library: 2 were genuine gaps and fixed (RDS backup retention, S3
log-bucket access logging), 2 were the two IAM wildcard false positives
described above, 1 duplicated the already-accepted egress finding, and 1
(RDS Performance Insights) was dismissed as a cost/observability setting
rather than a security control. Full reasoning for every dismissal lives in
[`docs/findings.md`](docs/findings.md) and in GitHub's Code Scanning alert
history.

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