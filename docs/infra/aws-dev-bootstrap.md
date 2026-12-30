# ShiftPulse AWS Dev Bootstrap & Phase 4 IaC Migration Inventory (`ap-south-1`)

This document records every manually provisioned AWS dev resource in project `090218608239` (selected Region `ap-south-1`, `FREE` plan with `\$120` credits) per [ADR-0003](../adr/0003-cicd-digest-pipeline-and-aws-dev-topology.md) so Phase 4 production hardening can cleanly import or replace them with Terraform/CDK.

## 1. Billing & Cost Guardrails

- **Project ID:** `090218608239` (`FREE` plan, `\$120.00` credits)
- **Selected Region:** `ap-south-1`
- **AWS Budgets:**
  - `shiftpulse-dev-credit-guardrail` (`\$120` USD monthly limit, alerts to `nimanthiperera414@gmail.com` at **25%**, **50%**, **80%** actual spend and **100%** forecasted spend)
  - `Zero-Spend-Budget` (`\$0.01` baseline alert)
- **Spend Status:** Verify credit/spend status in [AWS Settings → Billing](https://settings.aws.com/).

## 2. Provisioned AWS Resources (`ap-south-1`)

| Resource | Name / Identifier | Configuration & Guardrails |
| --- | --- | --- |
| **Amazon ECR (Backend)** | `shiftpulse/backend` (`090218608239.dkr.ecr.ap-south-1.amazonaws.com/shiftpulse/backend`) | Immutable tags (`IMMUTABLE`), AES-256 encryption, `BASIC` registry scanning (paid Inspector disabled), lifecycle policy keeps last 10 images & expires untagged after 1 day |
| **Amazon ECR (Frontend)** | `shiftpulse/frontend` (`090218608239.dkr.ecr.ap-south-1.amazonaws.com/shiftpulse/frontend`) | Immutable tags (`IMMUTABLE`), AES-256 encryption, `BASIC` registry scanning (paid Inspector disabled), lifecycle policy keeps last 10 images & expires untagged after 1 day |
| **Amazon S3** | `shiftpulse-dev-090218608239-ap-south-1` | Block Public Access (all 4 enabled), SSE-S3 (`AES256`) + Bucket Key, Versioning enabled, 7-day incomplete multipart abort rule |
| **VPC / Subnet** | `vpc-0e03d98f4277abfa3` / `subnet-02a6f309d482bb792` (`ap-south-1a`) | Default VPC public subnet |
| **Security Group** | `sg-08b426760cb44d9d2` (`shiftpulse-dev-ec2-sg`) | Inbound TCP `80` and `443` from `0.0.0.0/0` only; **zero SSH port `22`** |
| **EC2 Instance** | `i-08b90c581e654b8b2` (`shiftpulse-dev-ec2`) | `c7i-flex.large` (`x86_64`, 2 vCPU, 4 GB RAM — Free-Tier-eligible equivalent of `t3.medium` on the AWS `FREE` plan), Amazon Linux 2023 (`ami-0960c2f9139091f16`), 30 GB encrypted `gp3` root volume, **IMDSv2 required** (`HttpTokens=required`), Docker + Compose v2 + SSM Agent |
| **Elastic IP** | `13.204.33.141` (`eipalloc-044a57ce19934df1c`) | Associated to `i-08b90c581e654b8b2` (`eipassoc-0a8efeaa12c05e440`) |
| **EC2 IAM Role & Profile** | `shiftpulse-dev-ec2-role` (`arn:aws:iam::090218608239:role/shiftpulse-dev-ec2-role`) | `AmazonSSMManagedInstanceCore` + inline least-privilege policy (`ecr:GetAuthorizationToken`, ECR pull for `shiftpulse/*`, SSM `GetParameter*` on `/shiftpulse/dev/*`, S3 object/bucket access on `shiftpulse-dev-090218608239-ap-south-1`) |
| **GitHub OIDC Provider** | `arn:aws:iam::090218608239:oidc-provider/token.actions.githubusercontent.com` | Audience `sts.amazonaws.com` |
| **GitHub OIDC Deploy Role** | `shiftpulse-github-oidc-deploy-dev` (`arn:aws:iam::090218608239:role/shiftpulse-github-oidc-deploy-dev`) | Trust scoped with `StringEquals` to GitHub immutable OIDC subjects `repo:janaka4345@129352300/shift-pulse@1514818675:ref:refs/heads/main` and `repo:janaka4345@129352300/shift-pulse@1514818675:environment:dev`; least-privilege ECR push/pull on `shiftpulse/*` + SSM `SendCommand` on `i-08b90c581e654b8b2` |

> **Free-Plan Instance Type Note:** On the new AWS `FREE` plan in `ap-south-1`, `t3.medium` is blocked by Free Tier eligibility checks (`InvalidParameterCombination`). `c7i-flex.large` (`x86_64`, 2 vCPU, 4 GB RAM) is Free-Tier-eligible and matches the exact CPU/RAM footprint of `t3.medium` without burstable T-series CPU credit throttling.

## 3. GitHub Actions Configuration

- **Environment:** `dev`
- **Repository Variables:**
  - `AWS_DEPLOY_ROLE_ARN` = `arn:aws:iam::090218608239:role/shiftpulse-github-oidc-deploy-dev`
  - `AWS_DEV_EC2_INSTANCE_ID` = `i-08b90c581e654b8b2`

## 4. Runtime Configuration & Secrets (`/shiftpulse/dev/*`)

All dev configuration and secrets live solely in AWS SSM Parameter Store (`SecureString`, Standard tier, `\$0/month`) under `/shiftpulse/dev/*` and are fetched at deploy time by [scripts/deploy-aws-dev.sh](../../scripts/deploy-aws-dev.sh) into a root-owned `0600` file (`/opt/shiftpulse/.env.runtime`).

### Pre-Provisioned Base Parameters (28 `SecureString` Keys)

The following parameters are pre-provisioned in `ap-south-1` (with randomly generated secrets for DB, cookie, n8n, pgAdmin, and Flower) and must be imported/recreated in Phase 4 IaC:

- **Environment & Edge:** `APP_ENV`, `AUTH_MODE`, `ALLOW_SOFTWARE_DEVICE_KEYS`, `SITE_URL`, `EDGE_SITE_ADDRESS`, `CORS_ALLOWED_ORIGINS`, `WORKOS_REDIRECT_URI`, `WORKOS_COOKIE_PASSWORD`
- **PostgreSQL & Redis:** `POSTGRES_USER`, `POSTGRES_DB`, `POSTGRES_PASSWORD`, `APP_DB_USER`, `APP_DB_PASSWORD`, `DATABASE_URL`, `DATABASE_SYNC_URL`, `DATABASE_ADMIN_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`
- **Object Storage (S3):** `S3_REGION`, `S3_BUCKET`
- **Observability (Langfuse Cloud):** `LANGFUSE_ENABLED`, `LANGFUSE_BASE_URL`, `LANGFUSE_PROJECT_NAME`
- **Optional Admin Profiles:** `N8N_ENCRYPTION_KEY`, `PGADMIN_DEFAULT_EMAIL`, `PGADMIN_DEFAULT_PASSWORD`, `FLOWER_BASIC_AUTH`

### Populate External Secrets (WorkOS & Langfuse Cloud `shiftpulse-dev`)

1. Copy [infrastructure/aws-dev/.env.example](../../infrastructure/aws-dev/.env.example) to `infrastructure/aws-dev/.env` (gitignored).
2. Fill in your WorkOS (`WORKOS_API_KEY`, `WORKOS_CLIENT_ID`, `WORKOS_ISSUER`, `WORKOS_AUDIENCE`) and Langfuse Cloud `shiftpulse-dev` (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`) credentials.
3. Run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/sync-ssm-dev.ps1
   ```
   This writes each value directly to `/shiftpulse/dev/*` as `SecureString` (Standard tier) and automatically toggles `/shiftpulse/dev/LANGFUSE_ENABLED=true` when Langfuse keys are present.

## 5. DNS & Caddy HTTPS

1. Create a DNS `A` record at your domain registrar/DNS provider:
   - **Host:** `shift-pulse-dev.orynlabs.site`
   - **Type:** `A`
   - **Value:** `13.204.33.141`
2. [compose.aws-dev.yaml](../../compose.aws-dev.yaml) + [infrastructure/caddy/Caddyfile.aws-dev](../../infrastructure/caddy/Caddyfile.aws-dev) automatically provision and renew TLS certificates via Let's Encrypt on ports `80`/`443` with persistent `caddy_data` and `caddy_config` volumes.
3. `/healthz` and `/readyz` return `404` on the public edge; `/api/health` is public.

## 6. Accessing Admin UIs via SSM Session Manager Port-Forwarding

Zero SSH port `22` is open and admin UIs bind strictly to `127.0.0.1` on the EC2 host. Forward them locally on demand with AWS Session Manager:

```bash
# n8n (port 5678)
aws ssm start-session \
  --region ap-south-1 \
  --target i-08b90c581e654b8b2 \
  --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["5678"],"localPortNumber":["5678"]}'

# Flower (port 5555)
aws ssm start-session \
  --region ap-south-1 \
  --target i-08b90c581e654b8b2 \
  --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["5555"],"localPortNumber":["5555"]}'

# pgAdmin (port 5050)
aws ssm start-session \
  --region ap-south-1 \
  --target i-08b90c581e654b8b2 \
  --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["5050"],"localPortNumber":["5050"]}'
```

## 7. Interactive Shell Access (Zero SSH)

```bash
aws ssm start-session --region ap-south-1 --target i-08b90c581e654b8b2
```
