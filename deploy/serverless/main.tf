terraform {
  required_version = ">= 1.9"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.0" }
    random = { source = "hashicorp/random", version = "~> 3.0" }
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}
variable "name" {
  type    = string
  default = "cv-generator-serverless"
}
variable "image_tag" {
  type    = string
  default = ""
}
variable "stripe_secret_key" {
  type      = string
  default   = ""
  sensitive = true
}
variable "stripe_webhook_secret" {
  type      = string
  default   = ""
  sensitive = true
}
variable "stripe_price_id" {
  type    = string
  default = ""
}
variable "max_concurrency" {
  description = "Cap on parallel copies; -1 means no cap. New accounts with a low limit cannot set one."
  type        = number
  default     = -1
}

provider "aws" {
  region = var.region
  default_tags { tags = { Project = var.name } }
}

resource "aws_ecr_repository" "app" {
  name         = var.name
  force_delete = true
}

resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name
  policy = jsonencode({ rules = [{
    rulePriority = 1
    selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 3 }
    action       = { type = "expire" }
  }] })
}

resource "aws_iam_role" "fn" {
  name = var.name
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "lambda.amazonaws.com" } }]
  })
}

resource "aws_iam_role_policy_attachment" "logs" {
  role       = aws_iam_role.fn.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_cloudwatch_log_group" "fn" {
  name              = "/aws/lambda/${var.name}"
  retention_in_days = 14
}

resource "aws_lambda_function" "app" {
  function_name                  = var.name
  role                           = aws_iam_role.fn.arn
  package_type                   = "Image"
  image_uri                      = "${aws_ecr_repository.app.repository_url}:${var.image_tag}"
  architectures                  = ["x86_64"]
  memory_size                    = 1536
  timeout                        = 60
  reserved_concurrent_executions = var.max_concurrency

  environment {
    variables = { AUTH_CONFIG_PARAM = local.config_name, MAX_UPLOAD_MB = "4" }
  }

  depends_on = [aws_iam_role_policy_attachment.logs, aws_cloudwatch_log_group.fn]
}

# HTTPS included. Provider 6 adds the public invoke permissions for auth type NONE.
resource "aws_lambda_function_url" "app" {
  function_name      = aws_lambda_function.app.function_name
  authorization_type = "NONE"
}

output "url" { value = aws_lambda_function_url.app.function_url }
output "repository_url" { value = aws_ecr_repository.app.repository_url }
output "region" { value = var.region }
