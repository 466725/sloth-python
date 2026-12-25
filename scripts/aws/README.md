# ai-stock on AWS

Small, single-server deployment:

```text
Browser --HTTPS--> CloudFront --HTTP--> nginx on EC2 --> Spring Boot
                                                          |
                                              Packaged Next.js UI + API
Private S3 bucket --> versioned application JAR --> EC2
```

Terraform creates its own VPC and public subnet, one Amazon Linux 2023 EC2
instance, an encrypted private S3 artifact bucket, an instance role, and a
CloudFront distribution. No default VPC, SSH key, domain, certificate, load
balancer, NAT gateway, database, or container registry is required.

Only CloudFront's origin-facing addresses can reach port 80. nginx also checks
a generated origin header, so another CloudFront distribution cannot simply
use this server as its origin. Port 8080 is bound to localhost; SSH is closed.
Use AWS Systems Manager Session Manager for maintenance.

## Prerequisites

- An AWS account and credentials configured using AWS CLI (`aws configure sso`
  and `aws sso login`, or your existing credential mechanism).
- Permissions to manage EC2/VPC, S3, IAM (including passing the instance role),
  and CloudFront. Provisioning uses your credentials; EC2 receives only artifact
  read permission and the managed Systems Manager policy.
- Terraform 1.6+ (below 2.0), current Terragrunt with Terraform selected as its
  engine, and AWS CLI v2. For example, set `TG_TF_PATH=terraform` if Terragrunt
  otherwise selects OpenTofu.
- JDK 25+ and Maven 3.9+ to build the application. Maven packages the Next.js
  export and downloads its configured Node.js/npm tools.
- This checkout and its local state must be kept on a trusted machine.

## First deployment (PowerShell)

Run from the repository root:

```powershell
aws sts get-caller-identity
mvn -pl ai-stock package
# Continue only if the build succeeded.
$env:AWS_REGION = "us-east-1"
$env:TG_TF_PATH = "terraform"
# Optional when using a named AWS profile:
# $env:AWS_PROFILE = "your-profile"
Set-Location scripts\aws
terragrunt init
terragrunt plan
terragrunt apply
$url = terragrunt output -raw website_url
curl.exe --fail "$url/actuator/health"
curl.exe --fail "$url/api/hello"
Start-Process $url
```

Review the plan and apply only after each previous command succeeds.
CloudFront propagation can take several minutes. Terraform waits for the
distribution, but does **not** wait for cloud-init or application health. A
502/504 immediately afterward can mean the server is still bootstrapping;
check its logs rather than blindly applying again. Successful health and
greeting responses plus the rendered login page confirm deployment.

Defaults are `us-east-1` and `t3.micro` (x86_64, 1 GiB RAM). The app container is
limited to 640 MiB. Burstable CPU credits use standard mode to avoid surplus
credit charges. Use a T-family x86_64 instance with enough memory; ARM instance
types are not supported by this AMI configuration.

Optional overrides, set **before** planning:

```powershell
$env:AI_STOCK_INSTANCE_TYPE = "t3.small"
$env:AI_STOCK_JAR = "C:\absolute\path\to\ai-stock.jar"
```

## Update the webpage or API

From the repository root, rebuild and apply:

```powershell
mvn -pl ai-stock package
# Continue only if the build succeeded.
Set-Location scripts\aws
terragrunt plan
terragrunt apply
$url = terragrunt output -raw website_url
curl.exe --fail "$url/actuator/health"
curl.exe --fail "$url/api/hello"
```

The JAR checksum triggers an S3 upload and **replacement of the EC2 instance**;
bootstrap downloads that exact S3 version and checks its checksum. CloudFront's
origin changes to the new server, while the public HTTPS URL stays the same.
This deliberately simple approach has downtime during replacement and
propagation. Nothing on the EC2 filesystem is durable. Do not store application
data there. S3 retains old JAR versions; they incur storage charges until removed.
Plan can also pick up a newer Amazon Linux AMI and replace the server.

Caching is disabled for both the UI and API, avoiding stale pages and cached
login responses. All standard HTTP methods, cookies, query strings and viewer
headers (except Host) are forwarded, so adding API features needs no routing
changes. The container uses the official `eclipse-temurin:25-jre` image, pulled
from Docker Hub at startup; bootstrap needs internet access and can be affected
by registry outages or rate limits.

## Troubleshooting

In the AWS console, select the instance and choose **Connect > Session Manager**.
The SSM agent is included in Amazon Linux 2023; no inbound management port is
needed. Inspect:

```bash
sudo cloud-init status --long
sudo tail -n 100 /var/log/cloud-init-output.log
sudo journalctl -u ai-stock -n 100 --no-pager
sudo docker logs --tail 100 ai-stock
sudo nginx -t
curl --fail http://127.0.0.1:8080/actuator/health
```

A failed bootstrap is not fixed by an unchanged apply. Resolve the logged cause,
then intentionally recreate the instance:

```powershell
terragrunt apply -replace=aws_instance.app
```

## State, costs, and limitations

- Terragrunt stores local Terraform state under `scripts/aws/state`, not its
  cache. **Back it up securely; never commit or delete it while resources exist.**
  State and EC2 user data contain the origin token. Restrict AWS permissions to
  read them. Do not run concurrent deployments or share this local backend
  between machines. Move to a locked S3 backend before team/CI deployments.
- Commit provider lock files produced by `terragrunt init` with the Terraform
  source when available, and review dependency upgrades.
- This is **not guaranteed to be free** under an AWS plan or free tier. EC2,
  its public IPv4 address, EBS, S3, CloudFront requests/transfer, and applicable
  data transfer can incur charges. Configure AWS Budgets separately.
- HTTPS covers browser-to-CloudFront traffic only. CloudFront-to-EC2 uses HTTP
  over the public network, restricted by the security group and origin header.
  This is a demo baseline, **not suitable for real credentials or sensitive
  data**. Add origin TLS with a domain/certificate before handling those.
- The current login uses hard-coded demo credentials and provides no real
  authentication/session security. This infrastructure does not change that.
- There is one server and no high availability, autoscaling, backups of runtime
  data, or centralized app logging. For growth, first add real authentication,
  durable storage (such as RDS/S3), origin TLS and monitoring; move to multiple
  instances behind a load balancer when zero-downtime updates are needed.

## Remove the deployment

From `scripts/aws`, with the same region, credentials and existing state:

```powershell
terragrunt plan -destroy
terragrunt destroy
```

Destroy removes the entire deployment, **including every JAR version in the
artifact bucket**. CloudFront removal can take several minutes. Keep the state
until destruction completes. The JAR file must still exist because configuration
validates and hashes it; rebuild it or set `AI_STOCK_JAR` to an existing package.
