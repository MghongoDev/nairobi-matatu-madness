# Deploy to AWS

## What Terraform creates

One EC2 instance (t3.small by default) in the default VPC, an Elastic IP, a security group that allows port 80 from the CloudFront origin-facing managed prefix list, an IAM role with SSM access to the `/matatu/*` parameters, a private S3 bucket for the static site, and a CloudFront distribution with two origins: the API on HTTP port 80 and the S3 bucket. Terraform generates the admin, origin-verify and database secrets and stores them as SSM SecureString parameters. The user data clones the repository, writes `.env` from those parameters, and starts the production compose stack.

The default region is eu-north-1 and the project prefix is nairobi-matatu. Override them in `terraform/terraform.tfvars`.

The repository contains no Terraform state file, and the running deployment was changed with the AWS CLI after it was created, including the port 80 origin and the custom domain. Local `terraform plan`, `terraform apply` and `terraform output` therefore know nothing about the live resources. Treat the Terraform files as the specification for a fresh deployment and do not run `plan` or `apply` against the live account without importing or adopting its resources.

## Prerequisites

- AWS credentials that can create and manage the listed resources. The provider reads the standard AWS chain.
- Terraform 1.5 or newer.
- AWS CLI v2 and the Session Manager plugin for live checks and updates.
- Docker and CI access for the app image. The CI build pushes to GHCR.
- The instance runs an SSM agent, so you do not need SSH.

## Configure and apply in a fresh account

From the repository root:

```
cp terraform/terraform.tfvars.example terraform/terraform.tfvars
# edit terraform.tfvars only if you need to override the defaults
terraform -chdir=terraform init
terraform -chdir=terraform plan
terraform -chdir=terraform apply
```

A state file from this apply contains secret values. Keep it private and out of the repository. For a team, configure a remote backend with locking; the repository does not include one.

A fresh apply prints outputs such as `app_url`, `origin_ip` and `site_bucket`. The live account has no matching state file, so those outputs are not available there.

## Custom domain records

Production serves `matmadness.mwandairodavid.cv` through CloudFront. The ACM certificate for that name is issued in us-east-1 with ARN `arn:aws:acm:us-east-1:173535831046:certificate/698c8f5c-6350-4d0c-b7ff-225b1d68c9bf`. The owner adds these records at ola.cv:

| Purpose | Type | Name | Value |
| --- | --- | --- | --- |
| Certificate validation | CNAME | `_530eaa8e1c7a968ef36715d58c408cfc.matmadness.mwandairodavid.cv` | `_9fb7b08caba678defe5776e0f4a89daa.wzccmgtwzk.acm-validations.aws.` |
| Dashboard alias | CNAME | `matmadness.mwandairodavid.cv` | `d3cpzyf95joz0v.cloudfront.net` |

The validation record lets ACM issue and renew the certificate. The alias record points the custom name at the distribution. Terraform keeps `domain_name` and `acm_certificate_arn` empty by default, so a fresh deployment uses the generated `d3cpzyf95joz0v.cloudfront.net` name until both variables are set. CloudFront serves the custom name once the distribution has the alias and the issued ACM certificate and the alias record resolves.

## Build and deploy the application

CI builds and pushes the app image on every push to main. It tags the image `latest` and with the commit SHA. The production compose file uses `IMAGE_TAG=latest`, so the instance pulls the latest image.

The instance keeps a clone at `/opt/matatu/app` and its `.env` file. Find the running instance by tag, then update it with SSM:

```
INSTANCE_ID=$(aws ec2 describe-instances --region eu-north-1 \
  --filters "Name=tag:Name,Values=nairobi-matatu-app" "Name=instance-state-name,Values=running" \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
CMD_ID=$(aws ssm send-command --region eu-north-1 --instance-ids "$INSTANCE_ID" \
  --document-name AWS-RunShellScript \
  --parameters 'commands=["cd /opt/matatu/app && git fetch origin && git reset --hard origin/main && ./ops/deploy.sh latest"]' \
  --query 'Command.CommandId' --output text)
aws ssm get-command-invocation --region eu-north-1 --command-id "$CMD_ID" --instance-id "$INSTANCE_ID" \
  --query '{Status:Status,Output:StandardOutputContent,Error:StandardErrorContent}' --output text
```

`ops/deploy.sh` reads the `/matatu/postgres-password`, `/matatu/admin-token` and `/matatu/origin-verify` parameters from SSM and writes `/opt/matatu/app/.env` with mode 600. It then pulls the requested image tag, starts the production compose file and waits for `http://localhost/api/health`. The reset discards uncommitted changes on the instance. The pull and restart can take several minutes while images download; poll the invocation instead of using a short timeout.

The instance `.env` contains secrets. Do not print it.

## Verify

The custom domain and the generated CloudFront name both serve the API:

```
curl -fsS https://matmadness.mwandairodavid.cv/api/health
curl -fsS https://matmadness.mwandairodavid.cv/api/vehicles/latest
curl -fsS https://d3cpzyf95joz0v.cloudfront.net/api/health
```

All should return 200. The security group allows port 80 only from the CloudFront origin-facing prefix list, so a request to the instance public DNS name from a laptop times out instead of reaching the API:

```
ORIGIN=$(aws ec2 describe-instances --region eu-north-1 \
  --filters "Name=tag:Name,Values=nairobi-matatu-app" "Name=instance-state-name,Values=running" \
  --query 'Reservations[0].Instances[0].PublicDnsName' --output text)
curl -m 5 -s -o /dev/null -w '%{http_code}\n' "http://$ORIGIN/api/vehicles/latest"
```

Expect a timeout or status 000. Inside the allowed network path a request without the shared header returns 403. `/api/health` remains the exemption for probes.

## Roll back

The CI pipeline keeps SHA-tagged images. To roll back the application:

1. Choose the previous commit SHA.
2. Run the SSM command with `./ops/deploy.sh <sha>` in place of `./ops/deploy.sh latest`. The script writes that tag to `.env`, pulls it and restarts the stack.
3. Verify `/api/health` and `/api/vehicles/latest` on the custom domain.

Infrastructure changes have no Terraform state to roll back against in the live account. Record AWS CLI changes and undo them with the CLI, or rebuild from the desired Terraform inputs in a fresh account.

## Known limits

- One instance, no autoscaling or standby.
- No automated application database backups or restore drill in the repository.
- No dead-letter skip or replay tool. `ops/drill-replay.sh` resets the location-writer group as a replay drill.
- Only `vehicle_positions` rows older than 48 hours are pruned by the API retention job.
- The repository contains no Terraform state file for the live deployment.
