terraform {
  required_version = ">= 1.9"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 6.0" }
  }
}

variable "region" {
  type    = string
  default = "eu-central-1"
}
variable "name" {
  type    = string
  default = "cv-generator"
}
variable "kubernetes_version" {
  type    = string
  default = "1.36"
}
variable "api_allowed_cidrs" {
  description = "Addresses allowed to reach the Kubernetes API, e.g. [\"203.0.113.7/32\"]"
  type        = list(string)
}

provider "aws" {
  region = var.region
  default_tags { tags = { Project = var.name } }
}

data "aws_availability_zones" "up" { state = "available" }

module "vpc" {
  source  = "terraform-aws-modules/vpc/aws"
  version = "~> 6.0"

  name            = var.name
  cidr            = "10.0.0.0/16"
  azs             = slice(data.aws_availability_zones.up.names, 0, 2)
  private_subnets = ["10.0.0.0/19", "10.0.32.0/19"]
  public_subnets  = ["10.0.64.0/22", "10.0.68.0/22"]

  enable_nat_gateway = true
  single_nat_gateway = true # cheaper; a zone outage can cut outbound traffic

  public_subnet_tags  = { "kubernetes.io/role/elb" = "1" }
  private_subnet_tags = { "kubernetes.io/role/internal-elb" = "1" }
}

module "eks" {
  source  = "terraform-aws-modules/eks/aws"
  version = "~> 21.0"

  name               = var.name
  kubernetes_version = var.kubernetes_version
  vpc_id             = module.vpc.vpc_id
  subnet_ids         = module.vpc.private_subnets

  compute_config = {
    enabled    = true
    node_pools = ["general-purpose"]
  }

  endpoint_public_access                   = true
  endpoint_public_access_cidrs             = var.api_allowed_cidrs
  enable_cluster_creator_admin_permissions = true
  upgrade_policy                           = { support_type = "STANDARD" }
}

resource "aws_ecr_repository" "app" {
  name                 = var.name
  image_tag_mutability = "IMMUTABLE"
  force_delete         = true
  image_scanning_configuration { scan_on_push = true }
}

output "cluster_name" { value = module.eks.cluster_name }
output "region" { value = var.region }
output "repository_url" { value = aws_ecr_repository.app.repository_url }
