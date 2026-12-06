output "cluster_name" {
  value = module.eks.cluster_name
}

output "cluster_endpoint" {
  value = module.eks.cluster_endpoint
}

output "region" {
  value = var.aws_region
}

output "postgres_endpoint" {
  value     = aws_db_instance.postgres.address
  sensitive = true
}

output "redis_endpoint" {
  value     = aws_elasticache_replication_group.redis.primary_endpoint_address
  sensitive = true
}

output "raw_bucket" {
  value = aws_s3_bucket.raw.bucket
}

output "artifacts_bucket" {
  value = aws_s3_bucket.artifacts.bucket
}

output "ecr_repositories" {
  value = { for name, repo in aws_ecr_repository.services : name => repo.repository_url }
}

output "platform_secret_arn" {
  value     = aws_secretsmanager_secret.platform.arn
  sensitive = true
}
