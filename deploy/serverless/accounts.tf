data "aws_caller_identity" "me" {}

locals { config_name = "/${var.name}/auth" }

resource "aws_cognito_user_pool" "users" {
  name                     = var.name
  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]
  deletion_protection      = "ACTIVE"

  password_policy {
    minimum_length    = 12
    require_lowercase = true
    require_numbers   = true
  }
  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }
}

resource "aws_cognito_user_pool_domain" "users" {
  domain       = "${var.name}-${data.aws_caller_identity.me.account_id}"
  user_pool_id = aws_cognito_user_pool.users.id
}

resource "aws_cognito_user_pool_client" "web" {
  name                                 = "web"
  user_pool_id                         = aws_cognito_user_pool.users.id
  generate_secret                      = true
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid", "email"]
  supported_identity_providers         = ["COGNITO"]
  callback_urls                        = ["${aws_lambda_function_url.app.function_url}callback"]
  logout_urls                          = [aws_lambda_function_url.app.function_url]
  prevent_user_existence_errors        = "ENABLED"
}

resource "aws_cognito_user_group" "subscribers" {
  name         = "subscribers"
  user_pool_id = aws_cognito_user_pool.users.id
  description  = "Access granted by hand, without payment"
}

resource "aws_dynamodb_table" "users" {
  name         = var.name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "sub"
  attribute {
    name = "sub"
    type = "S"
  }
  point_in_time_recovery { enabled = true }
}

resource "random_password" "session" {
  length  = 48
  special = false
}

# A parameter, not environment variables: the sign-in client needs the function's URL first.
resource "aws_ssm_parameter" "auth" {
  name = local.config_name
  type = "SecureString"
  value = jsonencode({
    base_url              = aws_lambda_function_url.app.function_url
    session_secret        = random_password.session.result
    client_id             = aws_cognito_user_pool_client.web.id
    client_secret         = aws_cognito_user_pool_client.web.client_secret
    auth_domain           = "https://${aws_cognito_user_pool_domain.users.domain}.auth.${var.region}.amazoncognito.com"
    issuer                = "https://${aws_cognito_user_pool.users.endpoint}"
    table                 = aws_dynamodb_table.users.name
    stripe_secret_key     = var.stripe_secret_key
    stripe_webhook_secret = var.stripe_webhook_secret
    stripe_price_id       = var.stripe_price_id
  })
}

resource "aws_iam_role_policy" "accounts" {
  name = "accounts"
  role = aws_iam_role.fn.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["dynamodb:GetItem", "dynamodb:PutItem"], Resource = aws_dynamodb_table.users.arn },
    { Effect = "Allow", Action = "ssm:GetParameter",
    Resource = "arn:aws:ssm:${var.region}:${data.aws_caller_identity.me.account_id}:parameter${local.config_name}" }
  ] })
}

output "user_pool_id" { value = aws_cognito_user_pool.users.id }
