# Deploy to AWS

## What Terraform creates

One EC2 instance (t3.small by default) in the default VPC, an Elastic IP, a security group that allows port 8000, an IAM role with SSM read access to the `/matatu/*` parameters, a private S3 bucket for the static site, and a CloudFront distribution with two origins: the API and the S3 bucket. The user data clones the repository, writes `.env` with secrets, and starts the production compose stack.

The default region is eu-north-1 and the project prefix is nairobi-matatu. Override them in `terraform/terraform.tfvars`.

## Prerequisites

- AWS credentials that can create and manage the listed resources. The provider reads the standard AWS chain.
- Terraform 1.9 or newer.
- Docker and CI access for the app image. The CI build pushes to GHCR.
- The instance runs an SSM agent, so you do not need SSH.

## Configure and apply

From the repository root:

```
cp terraform/terraform.tfvars.example terraform/terraform.tfvars
# edit terraform.tfvars only if you need to override the defaults
terraform -chdir=terraform init
terraform -chdir=terraform plan
terraform -chdir=terraform apply
```

The state file is local and gitignored. It contains secret values. Do not share it. For a team, configure a remote backend with locking; the repository does not include one.

Apply prints outputs:

- `app_url`: the CloudFront URL for the dashboard and `/api/*`.
- `origin_ip`: the EC2 public DNS name for direct origin checks.
- `site_bucket`: the private S3 bucket for the static site.

## Custom domain records

CloudFront can serve `matmadness.mwandairodavid.cv` as an alternate domain name. The ACM certificate for that name is in us-east-1 with ARN `arn:aws:acm:us-east-1:173535831046:certificate/698c8f5c-6350-4d0c-b7ff-225b1d68c9bf`. The certificate is pending DNS validation until the owner adds these records at ola.cv:

| Purpose | Type | Name | Value |
| --- | --- | --- | --- |
| Certificate validation | CNAME | `_530eaa8e1c7a968ef36715d58c408cfc.matmadness.mwandairodavid.cv` | `_9fb7b08caba678defe5776e0f4a89daa.wzccmgtwzk.acm-validations.aws.` |
| Dashboard alias | CNAME | `matmadness.mwandairodavid.cv` | `d3cpzyf95joz0v.cloudfront.net` |

The validation record lets ACM issue and renew the certificate. The alias record points the custom name at the distribution. Terraform keeps `domain_name` and `acm_certificate_arn` empty by default, so the generated `d3cpzyf95joz0v.cloudfront.net` name stays the fallback. Set both variables when the certificate is issued to attach the alias in a fresh apply. CloudFront serves the custom name only after the distribution has the alias and the ACM certificate and the certificate is issued.

## Build and deploy the application

CI builds and pushes the app image on every push to main. It tags the image `latest` and with the commit SHA. The production compose file uses `IMAGE_TAG=latest`, so the instance pulls the latest image.

The instance keeps a clone at `/opt/matatu/app` and its `.env` file. Update the running stack with SSM:

```
INSTANCE_ID=$(terraform -chdir=terraform state show aws_instance.app | awk '/^ *id /{print $3}' | tr -d '"')
CMD_ID=$(aws ssm send-command --instance-ids "$INSTANCE_ID" --document-name AWS-RunShellScript --parameters "commands=cd /opt/matatu/app && git fetch origin && git reset --hard origin/main && docker compose --env-file .env -f infra/docker-compose.prod.yml pull && docker compose --env-file .env -f infra/docker-compose.prod.yml up -d" --query 'Command.CommandId' --output text)
aws ssm get-command-invocation --command-id "$CMD_ID" --instance-id "$INSTANCE_ID" --query '{Status:Status,Output:StandardOutputContent,Error:StandardErrorContent}' --output text
```

The reset discards uncommitted changes on the instance. The pull and restart can take several minutes while images download. Poll the invocation instead of using a short timeout.

The instance `.env` contains secrets. Do not print it. The production compose requires `DATABASE_URL` in that file; the bootstrap writes it.

## Verify

```
curl -fsS "$(terraform -chdir=terraform output -raw app_url)/api/health"
curl -fsS "$(terraform -chdir=terraform output -raw app_url)/api/vehicles/latest"
```

Both should return 200. A direct request to the origin without the shared header should return 403:

```
curl -s -o /dev/null -w '%{http_code}\n' "http://$(terraform -chdir=terraform output -raw origin_ip):8000/api/vehicles/latest"
```

The direct request uses the public DNS name and port 8000. The security group allows that port. The origin check should reject the request.

## Roll back

The CI pipeline keeps SHA-tagged images. To roll back the application:

1. Choose the previous commit SHA.
2. On the instance, set `IMAGE_TAG` in `/opt/matatu/app/.env` to that SHA.
3. Run the same pull and restart command.

Terraform rollbacks use `terraform apply` with the earlier state or configuration. The state file is local; keep a copy before destructive infrastructure changes.

## Known limits

- One instance, no autoscaling.
- No automated application database backups in the repository.
- No built-in application replay command.