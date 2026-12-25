# DSA on AWS

This is a starting point for a single-server DSA Web deployment:

```text
Allowed IPv4 address -> CloudFront + WAF -> nginx on EC2 -> DSA Docker container
                                                               |
                                                        MySQL container
Private S3 bucket -> Docker image archive -> EC2
```

The existing [Dockerfile](../../docker/Dockerfile) builds the React UI and
Python API together. Terraform creates a VPC, an Amazon Linux EC2 instance,
an encrypted private artifact bucket, a CloudFront distribution, and a WAF
IPv4 allowlist. MySQL runs on the same instance and is not exposed to the
network. Systems Manager Session Manager provides maintenance access without
SSH. There is no domain, certificate setup, load balancer, or NAT gateway.

**This is not a production or sensitive-data deployment.** DSA has no built-in
authentication. Anyone using the allowed public IP can access the app and its
settings, including shared networks and VPNs. Browser-to-CloudFront uses HTTPS,
but CloudFront-to-EC2 uses HTTP over the public network. The security group
limits origin traffic to CloudFront, and nginx checks an origin token; neither
provides origin encryption. Add proper authentication and origin TLS before
using real credentials or sensitive information.

## Prerequisites

- An AWS account, AWS CLI v2, and credentials configured for the account.
  The deployment needs EC2/VPC, S3, IAM, CloudFront, WAF and Systems Manager
  permissions. CloudFront WAF resources are created in `us-east-1`.
- Terraform 1.6 to 1.x, current Terragrunt, and Docker with an active Linux
  container engine. The image is built locally and uploaded to your S3 bucket;
  no container registry for the DSA image is required.
- A stable public **IPv4** address or CIDR range to allow. IPv6 viewers are not
  supported. Do not use a shared or broad range for private access.
- Enough local disk space to build and save the image. Keep the checkout and
  local Terraform state on a trusted machine.

## Deploy (PowerShell)

From the repository root, build the existing application image for the x86_64
instance and save it under the ignored AWS directory:

```powershell
docker build --platform linux/amd64 -t dsa:deployment -f docker\Dockerfile .
docker save --output scripts\aws\dsa-image.tar dsa:deployment
```

Continue only if both commands succeed. Then set the actual public IP or
network of the machine that will access the application, using a canonical
IPv4 CIDR (for one IP, use `/32`):

```powershell
aws sts get-caller-identity
$env:AWS_REGION = "us-east-1"
$env:TG_TF_PATH = "terraform"
$env:DSA_ALLOWED_CIDR = "<your-public-ip>/32"
# Optional:
# $env:AWS_PROFILE = "your-profile"
# $env:DSA_INSTANCE_TYPE = "t3.large"
# $env:DSA_IMAGE_PATH = "C:\absolute\path\to\dsa-image.tar"
Set-Location scripts\aws
terragrunt init
terragrunt plan
terragrunt apply
$url = terragrunt output -raw website_url
curl.exe -4 --fail "$url/api/health"
Start-Process $url
```

Review the plan and proceed only after each preceding command succeeds.
`DSA_ALLOWED_CIDR` is required on every plan, apply, and destroy; update it and
apply again if your public IP changes. WAF blocks all other addresses.
The default instance is `t3.medium` (x86_64, 4 GiB RAM) with a 40 GiB encrypted
root volume. Use an x86_64 T-family instance with sufficient memory; the
configuration uses standard burst credits.

CloudFront deployment can take several minutes. Terraform does not wait for
cloud-init or app health; an initial 502/504 may mean bootstrap is still running.
The health endpoint verifies the API responds, not that MySQL or an AI provider
is healthy. Open the UI and configure an AI provider through Settings when ready.
MySQL's application and root passwords are generated on the instance; they are
not Terraform inputs. The MySQL image is pulled from Docker Hub at bootstrap,
which requires internet access and may be affected by outages or rate limits.

## Update or troubleshoot

Rebuild and save the image using the commands above, then run `terragrunt plan`
and `terragrunt apply` from `scripts\aws` with the same environment variables.
An image checksum change **replaces the instance**, causing downtime and
deleting all application data and settings on that instance. A newer Amazon
Linux AMI can also cause replacement. WAF or CloudFront changes can take time
to propagate. Streaming behavior through CloudFront has not been verified.

To investigate, use **EC2 > Connect > Session Manager** and run:

```bash
sudo cloud-init status --long
sudo tail -n 100 /var/log/cloud-init-output.log
sudo journalctl -u dsa -u dsa-mysql -n 100 --no-pager
sudo nginx -t
curl --fail http://127.0.0.1:8000/api/health
```

An unchanged apply does not repair failed bootstrap. After investigating,
`terragrunt apply -replace=aws_instance.app` recreates the instance and
**deletes its data and settings**.

The offline access-control tests use mock providers and require Terraform 1.7+
and downloaded providers. From `scripts\aws`:

```powershell
terraform -chdir=terraform init -backend=false
terraform -chdir=terraform test
```

## State, data and costs

- Terraform state is local under `scripts/aws/state`, outside the Terragrunt
  cache. Back it up securely and never commit or delete it while resources
  exist. Do not run concurrent deployments or share it between machines. Use a
  locked remote backend before team or CI use. State and EC2 user data contain
  the CloudFront origin token; restrict access to both.
- MySQL data, DSA settings and local files live on the instance's root volume.
  They survive a normal reboot, **not instance replacement or destruction**.
  Database passwords and provider settings are stored on that instance. There
  are no backups; do not use this deployment for data you need to keep.
- S3 retains versioned image archives until destroy; large images and old
  versions incur storage charges. EC2, public IPv4, EBS, S3, CloudFront, WAF,
  and data transfer can also incur charges. Set up AWS Budgets separately.
- For a durable or production system, add external persistent storage and
  backups, authenticated access, origin TLS, monitoring and a remote state
  backend. This baseline has no high availability.

## Remove the deployment

From `scripts\aws`, use the same credentials, region, CIDR and existing state:

```powershell
terragrunt plan -destroy
terragrunt destroy
```

Destroy deletes the instance and all data on it, plus **every image version in
the artifact bucket**. Keep the state until destruction succeeds. The image
archive must still exist because the configuration hashes it; rebuild it or set
`DSA_IMAGE_PATH` to an existing archive.
