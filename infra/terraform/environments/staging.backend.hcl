# Terraform remote-state backend for staging.
# Fill in your S3 bucket and DynamoDB table (same account as dev/prod is fine).
#
# Usage:
#   cd infra/terraform
#   terraform init -backend-config=environments/staging.backend.hcl
#
bucket         = "meridian-terraform-state"   # same bucket as dev/prod; key is unique
key            = "staging/terraform.tfstate"
region         = "us-east-1"
dynamodb_table = "meridian-terraform-locks"
encrypt        = true
