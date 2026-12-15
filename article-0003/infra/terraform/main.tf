# Scaffold — expand with Batch CE/queue, Step Functions Map, ECS Fargate, ECR, IAM.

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