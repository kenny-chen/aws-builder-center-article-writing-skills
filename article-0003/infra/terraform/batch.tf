resource "aws_batch_compute_environment" "spot_graviton" {
  name         = "${var.name_prefix}-ce-spot-graviton"
  type         = "MANAGED"
  service_role = aws_iam_role.batch_service.arn

  compute_resources {
    type                = "SPOT"
    allocation_strategy = "SPOT_CAPACITY_OPTIMIZED"
    bid_percentage      = 100
    instance_type       = ["c7g.4xlarge"]
    max_vcpus           = 512
    min_vcpus           = 0
    desired_vcpus       = 0
    subnets             = [aws_subnet.batch_a.id, aws_subnet.batch_c.id]
    security_group_ids  = [aws_security_group.batch_workers.id]
    instance_role       = aws_iam_instance_profile.batch_ec2.arn
    tags                = local.common_tags
  }

  depends_on = [aws_iam_role_policy_attachment.batch_service]
}

resource "aws_iam_role" "batch_ec2_instance" {
  name = "${var.name_prefix}-batch-ec2"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
  tags = local.common_tags
}

resource "aws_iam_role_policy_attachment" "batch_ec2_ssm" {
  role       = aws_iam_role.batch_ec2_instance.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy_attachment" "batch_ec2_data" {
  role       = aws_iam_role.batch_ec2_instance.name
  policy_arn = aws_iam_policy.worker_data.arn
}

resource "aws_iam_instance_profile" "batch_ec2" {
  name = "${var.name_prefix}-batch-ec2"
  role = aws_iam_role.batch_ec2_instance.name
}

resource "aws_batch_job_queue" "spot" {
  name     = "${var.name_prefix}-batch-spot"
  state    = "ENABLED"
  priority = 1
  compute_environment_order {
    order               = 1
    compute_environment = aws_batch_compute_environment.spot_graviton.arn
  }
  tags = local.common_tags
}

resource "aws_batch_job_definition" "mc_worker" {
  name = "${var.name_prefix}-mc-worker"
  type = "container"

  platform_capabilities = ["EC2"]

  retry_strategy {
    attempts = 2
    evaluate_on_exit {
      action           = "RETRY"
      on_status_reason = "Host EC2 Spot Instance interrupted*"
    }
    evaluate_on_exit {
      action    = "EXIT"
      on_reason = "*"
    }
  }

  container_properties = jsonencode({
    image            = "${aws_ecr_repository.mc_worker.repository_url}:lab-latest"
    jobRoleArn = aws_iam_role.batch_job.arn
    resourceRequirements = [
      { type = "VCPU", value = "16" },
      { type = "MEMORY", value = "30720" },
    ]
    environment = [
      { name = "AWS_REGION", value = var.aws_region },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = "/aws/batch/${var.name_prefix}"
        awslogs-region        = var.aws_region
        awslogs-stream-prefix = "mc"
      }
    }
  })

  tags = local.common_tags
}

resource "aws_cloudwatch_log_group" "batch" {
  name              = "/aws/batch/${var.name_prefix}"
  retention_in_days = 7
  tags              = local.common_tags
}