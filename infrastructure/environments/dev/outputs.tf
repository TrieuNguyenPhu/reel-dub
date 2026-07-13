output "aws_region" {
  value       = var.aws_region
  description = "AWS region for the environment."
}

output "vpc_id" {
  value       = module.networking.vpc_id
  description = "VPC ID (public subnets only; no NAT Gateway)."
}

output "public_subnet_ids" {
  value = module.networking.public_subnet_ids
}

output "batch_task_security_group_id" {
  value       = module.networking.batch_task_security_group_id
  description = "Batch task security group (egress only)."
}

output "media_bucket_name" {
  value = module.storage.media_bucket_id
}

output "frontend_bucket_name" {
  value = module.storage.frontend_bucket_id
}

output "cloudfront_domain_name" {
  value = module.storage.cloudfront_domain_name
}

output "cloudfront_distribution_id" {
  value = module.storage.cloudfront_distribution_id
}

output "users_table_name" {
  value = module.database.users_table_name
}

output "jobs_table_name" {
  value = module.database.jobs_table_name
}

output "cognito_user_pool_id" {
  value = module.auth.user_pool_id
}

output "cognito_user_pool_client_id" {
  value       = module.auth.user_pool_client_id
  description = "Public SPA client ID (not a secret)."
}

output "cognito_issuer_url" {
  value = module.auth.issuer_url
}

output "api_endpoint" {
  value = module.api.api_endpoint
}

output "lambda_function_name" {
  value = module.api.lambda_function_name
}

output "lambda_execution_role_arn" {
  value = module.api.lambda_execution_role_arn
}

output "ecr_repository_url" {
  value = module.ecr.repository_url
}

output "batch_job_queue_name" {
  value = module.batch.job_queue_name
}

output "batch_job_definition_name" {
  value = module.batch.job_definition_name
}

output "batch_service_role_arn" {
  value = module.batch.batch_service_role_arn
}

output "batch_task_execution_role_arn" {
  value = module.batch.batch_task_execution_role_arn
}

output "video_worker_job_role_arn" {
  value = module.batch.video_worker_job_role_arn
}

output "batch_worker_log_group_name" {
  value = module.monitoring.batch_worker_log_group_name
}

output "budget_name" {
  value = module.monitoring.budget_name
}

output "vi_tts_secret_name" {
  value       = module.monitoring.vi_tts_secret_name
  description = "Secrets Manager secret name for TTS (set the value out-of-band)."
}

output "vi_tts_secret_arn" {
  value       = module.monitoring.vi_tts_secret_arn
  description = "Secrets Manager secret ARN for TTS (value is not in Terraform state)."
}

output "s3_prefixes" {
  value = {
    input  = module.storage.input_prefix
    work   = module.storage.work_prefix
    output = module.storage.output_prefix
  }
}

output "github_actions_ecr_push_role_arn" {
  value       = try(module.github_oidc[0].ecr_push_role_arn, null)
  description = "GitHub Actions OIDC role ARN for ECR image push (null when github_repository is empty)."
}

output "github_actions_frontend_deploy_role_arn" {
  value       = try(module.github_oidc[0].frontend_deploy_role_arn, null)
  description = "GitHub Actions OIDC role ARN for frontend deploy (null when github_repository is empty)."
}

output "github_actions_terraform_apply_role_arn" {
  value       = try(module.github_oidc[0].terraform_apply_role_arn, null)
  description = "GitHub Actions OIDC role ARN for terraform apply (null when github_repository is empty)."
}
