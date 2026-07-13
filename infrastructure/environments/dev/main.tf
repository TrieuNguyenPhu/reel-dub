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

  # Partial S3 backend. Pass bucket/key/region via -backend-config (see backend.hcl.example).
  # CI and shared applies must use remote state; never commit state or secrets.
  backend "s3" {}
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = local.common_tags
  }
}

data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  name_prefix = "${var.project_name}-${var.environment}"

  common_tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "terraform"
  }

  azs = slice(data.aws_availability_zones.available.names, 0, length(var.public_subnet_cidrs))
}

module "networking" {
  source = "../../modules/networking"

  name_prefix         = local.name_prefix
  vpc_cidr            = var.vpc_cidr
  public_subnet_cidrs = var.public_subnet_cidrs
  availability_zones  = local.azs
  tags                = local.common_tags
}

module "storage" {
  source = "../../modules/storage"

  name_prefix            = local.name_prefix
  input_prefix           = var.input_prefix
  work_prefix            = var.work_prefix
  output_prefix          = var.output_prefix
  input_expiration_days  = var.input_expiration_days
  work_expiration_days   = var.work_expiration_days
  output_expiration_days = var.output_expiration_days
  tags                   = local.common_tags
}

module "database" {
  source = "../../modules/database"

  name_prefix                    = local.name_prefix
  point_in_time_recovery_enabled = var.dynamodb_point_in_time_recovery
  tags                           = local.common_tags
}

module "auth" {
  source = "../../modules/auth"

  name_prefix   = local.name_prefix
  callback_urls = var.cognito_callback_urls
  logout_urls   = var.cognito_logout_urls
  tags          = local.common_tags
}

module "ecr" {
  source = "../../modules/ecr"

  name_prefix        = local.name_prefix
  retain_image_count = var.ecr_retain_image_count
  tags               = local.common_tags
}

module "monitoring" {
  source = "../../modules/monitoring"

  name_prefix               = local.name_prefix
  log_retention_days        = var.log_retention_days
  budget_limit_usd          = var.budget_limit_usd
  budget_notification_email = var.budget_notification_email
  tags                      = local.common_tags
}

module "batch" {
  source = "../../modules/batch"

  name_prefix        = local.name_prefix
  vpc_id             = module.networking.vpc_id
  subnet_ids         = module.networking.public_subnet_ids
  security_group_ids = [module.networking.batch_task_security_group_id]
  ecr_repository_arn = module.ecr.repository_arn
  ecr_repository_url = module.ecr.repository_url
  media_bucket_arn   = module.storage.media_bucket_arn
  media_bucket_id    = module.storage.media_bucket_id
  jobs_table_arn     = module.database.jobs_table_arn
  jobs_table_name    = module.database.jobs_table_name
  input_prefix       = module.storage.input_prefix
  work_prefix        = module.storage.work_prefix
  output_prefix      = module.storage.output_prefix
  log_group_name     = module.monitoring.batch_worker_log_group_name
  image_tag          = var.batch_image_tag
  vcpu               = var.batch_vcpu
  memory             = var.batch_memory
  max_vcpus          = var.batch_max_vcpus
  tts_secret_arn     = module.monitoring.vi_tts_secret_arn
  tts_secret_name    = module.monitoring.vi_tts_secret_name
  tags               = local.common_tags
}

module "api" {
  source = "../../modules/api"

  name_prefix                 = local.name_prefix
  media_bucket_arn            = module.storage.media_bucket_arn
  media_bucket_id             = module.storage.media_bucket_id
  users_table_arn             = module.database.users_table_arn
  users_table_name            = module.database.users_table_name
  jobs_table_arn              = module.database.jobs_table_arn
  jobs_table_name             = module.database.jobs_table_name
  batch_job_queue_arn         = module.batch.job_queue_arn
  batch_job_definition_arn    = module.batch.job_definition_arn
  cognito_user_pool_id        = module.auth.user_pool_id
  cognito_user_pool_client_id = module.auth.user_pool_client_id
  input_prefix                = module.storage.input_prefix
  work_prefix                 = module.storage.work_prefix
  output_prefix               = module.storage.output_prefix
  log_group_name              = module.monitoring.api_log_group_name
  log_retention_days          = var.log_retention_days
  tags                        = local.common_tags
}

module "github_oidc" {
  count  = var.github_repository == "" ? 0 : 1
  source = "../../modules/github_oidc"

  name_prefix                    = local.name_prefix
  github_repository              = var.github_repository
  github_deploy_environment      = var.github_deploy_environment
  ecr_repository_arn             = module.ecr.repository_arn
  frontend_bucket_arn            = module.storage.frontend_bucket_arn
  cloudfront_distribution_arn    = module.storage.cloudfront_distribution_arn
  terraform_state_bucket_arn     = var.terraform_state_bucket_arn
  terraform_state_lock_table_arn = var.terraform_state_lock_table_arn
  tags                           = local.common_tags
}
