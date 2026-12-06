variable "aws_region" {
  type        = string
  description = "AWS region for all resources."
  default     = "us-east-1"
}

variable "environment" {
  type        = string
  description = "Environment name (dev, staging, prod)."
  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging, or prod."
  }
}

variable "project" {
  type        = string
  default     = "meridian"
}

variable "vpc_cidr" {
  type    = string
  default = "10.40.0.0/16"
}

variable "cluster_version" {
  type    = string
  default = "1.29"
}

variable "node_instance_types" {
  type    = list(string)
  default = ["m6i.large"]
}

variable "node_min_size" {
  type    = number
  default = 2
}

variable "node_max_size" {
  type    = number
  default = 8
}

variable "node_desired_size" {
  type    = number
  default = 3
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.medium"
}

variable "redis_node_type" {
  type    = string
  default = "cache.t4g.medium"
}

variable "domain_name" {
  type        = string
  description = "Public hostname for the API gateway."
  default     = "api.meridian.example.com"
}

variable "argocd_chart_version" {
  type    = string
  default = "7.3.11"
}

variable "kube_prometheus_chart_version" {
  type    = string
  default = "58.4.0"
}

variable "eks_public_access_cidrs" {
  type        = list(string)
  description = <<-EOT
    CIDRs allowed to reach the EKS API server public endpoint.
    Default is open (0.0.0.0/0) for compatibility; production deployments MUST
    restrict this to known corporate/VPN CIDR ranges.
    Example: ["203.0.113.0/24", "198.51.100.0/24"]
  EOT
  default = ["0.0.0.0/0"]
}
