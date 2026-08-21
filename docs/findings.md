
## Network scan — VPC + security group

Running total: 18 failed, 8 passed

| Check | Issue | Severity | Verdict |
|---|---|---|---|
| CKV_AWS_24 | SSH (22) open to 0.0.0.0/0 | High | Fix |
| CKV_AWS_25 | RDP (3389) open to 0.0.0.0/0 | High | Fix |
| CKV2_AWS_12 | Default SG allows all traffic | High | Fix |
| CKV2_AWS_11 | VPC flow logs disabled | Medium | Fix — detection gap |
| CKV_AWS_382 | Unrestricted egress | Medium | Fix — exfil path |
| CKV_AWS_23 | Rules missing descriptions | Low | Fix — hygiene |
| CKV2_AWS_5 | SG not attached to a resource | Info | Accept — no EC2 yet |

## IAM scan

Running total: 31 failed, 23 passed

| Check | Resource | Issue | Severity | Verdict |
|---|---|---|---|---|
| CKV_AWS_62/63/286/287/288/289/290/355, CKV2_AWS_40 | app_policy | Action:* on Resource:* — full admin | Critical | Fix — 9 findings, one root cause |
| CKV_AWS_60 | ci_role | Trust policy allows any AWS principal | Critical | Fix |
| CKV_AWS_286/289/355 | ci_policy | Escalation primitives on Resource:* | High | Fix |

Note: ci_policy passes every wildcard-action check (no literal `*`) but still
fails the escalation check. Checkov flags escalation-capable permissions; it
does not trace where the path leads or how many hops it takes.

## EC2 + RDS scan

Running total: 45 failed, 30 passed

| Check | Resource | Issue | Severity | Verdict |
|---|---|---|---|---|
| CKV_AWS_79 | app_server | IMDSv1 enabled | Critical | Fix — SSRF-to-credential-theft path |
| CKV_AWS_88 | app_server | Public IP assigned | High | Fix |
| CKV_AWS_8 | app_server | Root volume unencrypted | Medium | Fix |
| CKV2_AWS_41 | app_server | No IAM role attached | Low | Fix |
| CKV_AWS_17 | app_db | Publicly accessible | Critical | Fix |
| CKV_AWS_16 | app_db | Storage unencrypted | High | Fix |
| CKV_AWS_293 | app_db | No deletion protection | Medium | Fix |
| CKV_AWS_161 | app_db | No IAM authentication | Medium | Fix |
| CKV_AWS_129/157/118/226, CKV2_AWS_60 | app_db | Logging, Multi-AZ, monitoring, auto-upgrade, snapshot tags | Low | Fix — ops hardening |
| CKV_AWS_126/135 | app_server | Detailed monitoring, EBS optimization | Info | Accept — cost/perf, not security |

## Secrets scan

Checkov secrets framework run standalone: 0 findings. The hardcoded RDS
password in compute.tf was NOT detected — Checkov's console masking of
password-shaped fields is cosmetic, not a rule match. This is the gap
gitleaks is added to close in Week 2.

## tfsec scan

27 findings: 4 critical, 13 high, 6 medium, 4 low, 8 passed.
Heavy overlap with Checkov (same static analysis, same misconfigurations) —
expected, not a bug in either tool.

Notable disagreement: tfsec flags the S3 bucket as unencrypted (HIGH,
aws-s3-enable-bucket-encryption). Checkov's CKV_AWS_19 for the same bucket
PASSED. Checkov accepts AWS's default server-side encryption as sufficient;
tfsec requires an explicit encryption configuration resource. Same
infrastructure, opposite verdict — the tools encode different definitions
of "encrypted," not a detection gap in either one.

## Trivy config scan

22 misconfigurations: compute.tf 8, network.tf 7, s3.tf 7.
Overlaps Checkov and tfsec on all major issues (IMDSv1, public RDS, open
SSH/RDP/egress, S3 public-access-block, missing versioning/logging).

Encryption disagreement: Trivy's AWS-0132 flags the S3 bucket for lacking a
customer-managed key — agreeing with tfsec, not Checkov's CKV_AWS_19 pass.
2-of-3 tools want an explicit CMK; this is a judgment-call baseline
difference, not a detection bug.

## Secrets scan — cross-tool comparison

Three dedicated secret-scanning paths, one hardcoded RDS password
(compute.tf), zero detections:

| Tool | Result | Reason |
|---|---|---|
| Checkov (secrets framework) | Scanned, 0 findings | Ran its detection rules against the file; no pattern matched a plain dictionary-style password |
| Trivy (secret scanner) | Scanned, 0 findings | Log shows 0 "language-specific files" — .tf does not appear to be treated as a scannable type by default |
| gitleaks | Scanned (~24.7 KB), 0 findings | Default rules target shaped secrets (API key prefixes, high-entropy strings); a readable password like "SuperSecret123!" doesn't match either pattern |

Takeaway: pattern- and entropy-based secret scanning reliably catches
machine-generated credentials (API keys, tokens) but is weak against
human-chosen passwords embedded in IaC. This is the motivating case for
the custom Checkov policy planned in Week 3 — flag any literal value
assigned to a sensitive-sounding attribute name (password, secret, token),
independent of what the value looks like.

## Custom policy: CKV_CUSTOM_1

Motivated directly by the three-tool secrets-scan miss documented above.
Checkov's secrets engine, Trivy's secret scanner, and gitleaks all failed
to catch a hardcoded RDS password because their detection is pattern- or
entropy-based, and a human-chosen password like "SuperSecret123!" doesn't
match either signature.

CKV_CUSTOM_1 takes a different approach: it flags any literal value on an
attribute whose *name* looks sensitive (password, secret, token, api_key,
access_key), independent of what the value looks like. Detection by
attribute name instead of value shape closes exactly the gap the other
three tools shared.

Debugging note: an early version produced a false positive on the real
RDS password (var.db_password), because Checkov's internal graph-renderer
strips the ${ } wrapper from attributes that are entirely one
interpolation — so the check received the bare string "var.db_password",
not "${var.db_password}". Confirmed via a debug print against Checkov's
actual runtime conf, then fixed by broadening the reference-detection
pattern to match bare dotted references (var.x, local.x, data.x.y) in
addition to the ${...} form.

Verified with a true-positive/true-negative pair: a fixture with a
hardcoded literal password fails; the real terraform/ directory, where
the RDS password is a variable reference, passes cleanly.


## CKV_CUSTOM_5 — accepted exception: outbound HTTPS on `aws_security_group.web`

**Finding:** the web security group permits egress to `0.0.0.0/0` on port 443/tcp.

**Decision:** accepted, not remediated.

**Reasoning:** the instance needs outbound HTTPS to function — SSM Agent
connectivity, package updates, and AWS API calls all require it. Egress is
already narrowed to a single port and protocol rather than left wide open.

Denying egress outright would break the workload, and a control that breaks
the thing it protects gets reverted. The appropriate mitigation is VPC
interface endpoints with an endpoint policy, keeping AWS-bound traffic off
the public internet entirely — infrastructure beyond this project's static-
analysis scope.

**Residual risk:** outbound HTTPS to arbitrary hosts remains a viable path for
data exfiltration and C2 beaconing. Detection, not prevention, is the control
layer for this — VPC Flow Logs are enabled and shipped to a KMS-encrypted
CloudWatch log group.