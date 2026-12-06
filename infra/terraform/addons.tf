resource "aws_iam_role" "external_secrets" {
  name = "${local.name}-external-secrets"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = { Federated = module.eks.oidc_provider_arn }
      Action = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "${module.eks.oidc_provider}:sub" = "system:serviceaccount:external-secrets:external-secrets"
          "${module.eks.oidc_provider}:aud" = "sts.amazonaws.com"
        }
      }
    }]
  })
  tags = local.tags
}

resource "aws_iam_role_policy" "external_secrets" {
  role = aws_iam_role.external_secrets.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]
      Resource = [aws_secretsmanager_secret.platform.arn]
    }]
  })
}

resource "helm_release" "external_secrets" {
  name             = "external-secrets"
  namespace        = "external-secrets"
  create_namespace = true
  repository       = "https://charts.external-secrets.io"
  chart            = "external-secrets"
  version          = "0.9.19"
  set {
    name  = "serviceAccount.annotations.eks\\.amazonaws\\.com/role-arn"
    value = aws_iam_role.external_secrets.arn
  }
}

resource "helm_release" "ingress_nginx" {
  name             = "ingress-nginx"
  namespace        = "ingress-nginx"
  create_namespace = true
  repository       = "https://kubernetes.github.io/ingress-nginx"
  chart            = "ingress-nginx"
  version          = "4.10.1"
  set {
    name  = "controller.metrics.enabled"
    value = "true"
  }
  set {
    name  = "controller.service.annotations.service\\.beta\\.kubernetes\\.io/aws-load-balancer-type"
    value = "nlb"
  }
}

resource "helm_release" "qdrant" {
  name             = "qdrant"
  namespace        = "meridian"
  create_namespace = true
  repository       = "https://qdrant.github.io/qdrant-helm"
  chart            = "qdrant"
  version          = "0.9.3"
  set {
    name  = "replicaCount"
    value = var.environment == "prod" ? "3" : "1"
  }
  set {
    name  = "persistence.size"
    value = var.environment == "prod" ? "100Gi" : "20Gi"
  }
  set {
    name  = "service.type"
    value = "ClusterIP"
  }
}

resource "helm_release" "neo4j" {
  name             = "neo4j"
  namespace        = "meridian"
  create_namespace = true
  repository       = "https://helm.neo4j.com/neo4j"
  chart            = "neo4j"
  version          = "5.21.0"
  set {
    name  = "neo4j.password"
    value = random_password.neo4j.result
  }
  set {
    name  = "volumes.data.mode"
    value = "defaultStorageClass"
  }
  set {
    name  = "volumes.data.defaultStorageClass.requestedSize"
    value = var.environment == "prod" ? "100Gi" : "20Gi"
  }
}

resource "helm_release" "argocd" {
  name             = "argocd"
  namespace        = "argocd"
  create_namespace = true
  repository       = "https://argoproj.github.io/argo-helm"
  chart            = "argo-cd"
  version          = var.argocd_chart_version
  set {
    name  = "server.insecure"
    value = "false"
  }
  set {
    name  = "configs.params.server\\.insecure"
    value = "false"
  }
}

resource "helm_release" "kube_prometheus_stack" {
  name             = "kube-prometheus-stack"
  namespace        = "observability"
  create_namespace = true
  repository       = "https://prometheus-community.github.io/helm-charts"
  chart            = "kube-prometheus-stack"
  version          = var.kube_prometheus_chart_version
  values = [yamlencode({
    grafana = {
      adminPassword = "managed-by-external-secret"
      sidecar = { dashboards = { enabled = true } }
    }
    prometheus = {
      prometheusSpec = {
        retention = var.environment == "prod" ? "30d" : "7d"
      }
    }
  })]
}
