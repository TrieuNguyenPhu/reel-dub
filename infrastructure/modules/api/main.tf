terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
  }
}

variable "name_prefix" {
  type = string

  validation {
    condition     = can(regex("^[a-z0-9-]+$", var.name_prefix))
    error_message = "name_prefix must contain only lowercase letters, numbers, and hyphens."
  }
}

variable "media_bucket_arn" {
  type = string
}

variable "media_bucket_id" {
  type = string
}

variable "users_table_arn" {
  type = string
}

variable "users_table_name" {
  type = string
}

variable "jobs_table_arn" {
  type = string
}

variable "jobs_table_name" {
  type = string
}

variable "batch_job_queue_arn" {
  type = string
}

variable "batch_job_definition_arn" {
  type = string
}

variable "cognito_user_pool_id" {
  type = string
}

variable "cognito_user_pool_client_id" {
  type = string
}

variable "input_prefix" {
  type = string
}

variable "work_prefix" {
  type = string
}

variable "output_prefix" {
  type = string
}

variable "log_group_name" {
  type = string
}

variable "log_retention_days" {
  type = number

  validation {
    condition = contains([
      1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1827, 3653
    ], var.log_retention_days)
    error_message = "log_retention_days must be a valid CloudWatch Logs retention value."
  }
}

variable "tags" {
  type    = map(string)
  default = {}
}

data "aws_region" "current" {}
data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

locals {
  lambda_source = <<-EOT
    exports.handler = async () => ({
      statusCode: 200,
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        status: "ok",
        service: "reel-dub-api",
        timestamp: new Date().toISOString(),
      }),
    });
  EOT

  media_object_arns = [
    "${var.media_bucket_arn}/${var.input_prefix}*",
    "${var.media_bucket_arn}/${var.work_prefix}*",
    "${var.media_bucket_arn}/${var.output_prefix}*",
    "${var.media_bucket_arn}/users/*",
  ]
}

data "archive_file" "lambda_stub" {
  type        = "zip"
  output_path = "${path.module}/api-handler.zip"

  source {
    content  = local.lambda_source
    filename = "index.js"
  }
}

# ---------------------------------------------------------------------------
# Lambda execution role (least privilege)
# ---------------------------------------------------------------------------

resource "aws_iam_role" "lambda_execution" {
  name = "${var.name_prefix}-lambda-execution"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
      Action = "sts:AssumeRole"
    }]
  })

  tags = var.tags
}

resource "aws_iam_role_policy" "lambda_execution" {
  name = "${var.name_prefix}-lambda-execution"
  role = aws_iam_role.lambda_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "Logs"
        Effect = "Allow"
        Action = [
          "logs:CreateLogStream",
          "logs:PutLogEvents",
        ]
        Resource = "arn:${data.aws_partition.current.partition}:logs:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:log-group:${var.log_group_name}:*"
      },
      {
        Sid    = "DynamoDbUsersJobs"
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:Query",
          "dynamodb:DeleteItem",
        ]
        Resource = [
          var.users_table_arn,
          var.jobs_table_arn,
          "${var.jobs_table_arn}/index/*",
        ]
      },
      {
        Sid      = "S3List"
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = var.media_bucket_arn
        Condition = {
          StringLike = {
            "s3:prefix" = [
              var.input_prefix,
              "${trimsuffix(var.input_prefix, "/")}/*",
              var.work_prefix,
              "${trimsuffix(var.work_prefix, "/")}/*",
              var.output_prefix,
              "${trimsuffix(var.output_prefix, "/")}/*",
              "users/",
              "users/*",
            ]
          }
        }
      },
      {
        Sid    = "S3Objects"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:DeleteObject",
          "s3:AbortMultipartUpload",
        ]
        Resource = local.media_object_arns
      },
      {
        Sid    = "BatchSubmit"
        Effect = "Allow"
        Action = [
          "batch:SubmitJob",
          "batch:DescribeJobs",
          "batch:TagResource",
        ]
        Resource = [
          var.batch_job_queue_arn,
          var.batch_job_definition_arn,
          "arn:${data.aws_partition.current.partition}:batch:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:job/*",
        ]
      }
    ]
  })
}

resource "aws_lambda_function" "api" {
  function_name    = "${var.name_prefix}-api"
  role             = aws_iam_role.lambda_execution.arn
  handler          = "index.handler"
  runtime          = "nodejs20.x"
  filename         = data.archive_file.lambda_stub.output_path
  source_code_hash = data.archive_file.lambda_stub.output_base64sha256
  timeout          = 29
  memory_size      = 256

  environment {
    variables = {
      MEDIA_BUCKET_NAME            = var.media_bucket_id
      USERS_TABLE_NAME             = var.users_table_name
      JOBS_TABLE_NAME              = var.jobs_table_name
      BATCH_JOB_QUEUE              = var.batch_job_queue_arn
      BATCH_JOB_DEFINITION         = var.batch_job_definition_arn
      INPUT_PREFIX                 = var.input_prefix
      INTERMEDIATE_PREFIX          = var.work_prefix
      OUTPUT_PREFIX                = var.output_prefix
      COGNITO_USER_POOL_ID         = var.cognito_user_pool_id
      COGNITO_CLIENT_ID            = var.cognito_user_pool_client_id
      MONTHLY_JOB_QUOTA            = "20"
      MAX_UPLOAD_BYTES             = "524288000"
      UPLOAD_URL_EXPIRES_SECONDS   = "900"
      DOWNLOAD_URL_EXPIRES_SECONDS = "900"
      ALLOWED_CONTENT_TYPES        = "video/mp4,video/quicktime,video/webm"
    }
  }

  depends_on = [
    aws_iam_role_policy.lambda_execution,
    aws_cloudwatch_log_group.api,
  ]

  tags = var.tags
}

resource "aws_cloudwatch_log_group" "api" {
  name              = var.log_group_name
  retention_in_days = var.log_retention_days
  tags              = var.tags
}

# ---------------------------------------------------------------------------
# API Gateway HTTP API + Cognito JWT authorizer
# ---------------------------------------------------------------------------

resource "aws_apigatewayv2_api" "http" {
  name          = "${var.name_prefix}-http"
  protocol_type = "HTTP"

  cors_configuration {
    allow_headers = ["authorization", "content-type"]
    allow_methods = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
    allow_origins = ["*"]
    max_age       = 300
  }

  tags = var.tags
}

resource "aws_apigatewayv2_authorizer" "cognito" {
  api_id           = aws_apigatewayv2_api.http.id
  authorizer_type  = "JWT"
  identity_sources = ["$request.header.Authorization"]
  name             = "${var.name_prefix}-cognito"

  jwt_configuration {
    audience = [var.cognito_user_pool_client_id]
    issuer   = "https://cognito-idp.${data.aws_region.current.name}.amazonaws.com/${var.cognito_user_pool_id}"
  }
}

resource "aws_apigatewayv2_integration" "lambda" {
  api_id                 = aws_apigatewayv2_api.http.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.api.invoke_arn
  integration_method     = "POST"
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "health" {
  api_id    = aws_apigatewayv2_api.http.id
  route_key = "GET /health"
  target    = "integrations/${aws_apigatewayv2_integration.lambda.id}"
}

resource "aws_apigatewayv2_route" "proxy" {
  api_id             = aws_apigatewayv2_api.http.id
  route_key          = "ANY /{proxy+}"
  target             = "integrations/${aws_apigatewayv2_integration.lambda.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.http.id
  name        = "$default"
  auto_deploy = true

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api_access.arn
    format = jsonencode({
      requestId      = "$context.requestId"
      ip             = "$context.identity.sourceIp"
      requestTime    = "$context.requestTime"
      httpMethod     = "$context.httpMethod"
      routeKey       = "$context.routeKey"
      status         = "$context.status"
      protocol       = "$context.protocol"
      responseLength = "$context.responseLength"
    })
  }

  tags = var.tags
}

resource "aws_cloudwatch_log_group" "api_access" {
  name              = "${var.log_group_name}-access"
  retention_in_days = var.log_retention_days
  tags              = var.tags
}

resource "aws_lambda_permission" "apigw" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.http.execution_arn}/*/*"
}

output "api_endpoint" {
  value       = aws_apigatewayv2_api.http.api_endpoint
  description = "HTTP API invoke URL."
}

output "api_id" {
  value = aws_apigatewayv2_api.http.id
}

output "lambda_function_name" {
  value = aws_lambda_function.api.function_name
}

output "lambda_function_arn" {
  value = aws_lambda_function.api.arn
}

output "lambda_execution_role_arn" {
  value = aws_iam_role.lambda_execution.arn
}
