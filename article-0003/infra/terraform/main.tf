# One apply provisions S3, ECR, IAM, Batch Spot (B), Step Functions Map (M), ECS Fargate (F).

resource "aws_s3_bucket" "paths" {
  bucket = var.paths_bucket_name
}

resource "aws_s3_bucket_versioning" "paths" {
  bucket = aws_s3_bucket.paths.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_ecr_repository" "mc_worker" {
  name                 = "${var.name_prefix}-mc-worker"
  image_tag_mutability = "MUTABLE"
}

output "paths_bucket" {
  value = aws_s3_bucket.paths.bucket
}

output "ecr_repository_url" {
  value = aws_ecr_repository.mc_worker.repository_url
}

output "batch_job_queue_name" {
  value = aws_batch_job_queue.spot.name
}

output "batch_job_definition_name" {
  value = aws_batch_job_definition.mc_worker.name
}

output "sfn_state_machine_arn" {
  value = aws_sfn_state_machine.map_mc.arn
}

output "ecs_cluster_name" {
  value = aws_ecs_cluster.workers.name
}

output "sqs_chunks_queue_url" {
  value = aws_sqs_queue.chunks.url
}