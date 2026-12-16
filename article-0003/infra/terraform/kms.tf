resource "aws_kms_key" "manifests" {
  description             = "SSE-KMS for macro manifests and run outputs"
  deletion_window_in_days = 7
  tags                    = local.common_tags
}

resource "aws_kms_alias" "manifests" {
  name          = "alias/${var.name_prefix}-mc-manifests"
  target_key_id = aws_kms_key.manifests.key_id
}

resource "aws_s3_bucket_server_side_encryption_configuration" "paths" {
  bucket = aws_s3_bucket.paths.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.manifests.arn
    }
  }
}