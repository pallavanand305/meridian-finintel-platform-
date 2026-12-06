bucket         = "meridian-terraform-state"
key            = "prod/terraform.tfstate"
region         = "us-east-1"
dynamodb_table = "meridian-terraform-locks"
encrypt        = true
