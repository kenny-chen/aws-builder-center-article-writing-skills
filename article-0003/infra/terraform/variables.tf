variable "aws_region" {
  type        = string
  description = "Lab Region (same for all stacks)."
  default     = "ap-northeast-1"
}

variable "name_prefix" {
  type        = string
  description = "Resource name prefix."
  default     = "article-0003"
}

variable "paths_bucket_name" {
  type        = string
  description = "Globally unique S3 bucket for macro Parquet paths and run outputs."
}

variable "vpc_cidr" {
  type        = string
  description = "VPC CIDR for Batch EC2 and Fargate workers."
  default     = "10.30.0.0/16"
}

variable "ecs_prewarm_count" {
  type        = number
  description = "ECS desiredCount before 10M enqueue (stack F warm-up)."
  default     = 8
}