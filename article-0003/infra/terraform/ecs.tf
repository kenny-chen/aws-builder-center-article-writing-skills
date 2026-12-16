resource "aws_ecs_cluster" "workers" {
  name = "${var.name_prefix}-mc"
  tags = local.common_tags
}

resource "aws_sqs_queue" "chunks" {
  name                       = "${var.name_prefix}-mc-chunks"
  visibility_timeout_seconds = 3600
  tags                       = local.common_tags
}

resource "aws_ecs_task_definition" "worker" {
  family                   = "${var.name_prefix}-mc-worker"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "4096"
  memory                   = "8192"
  execution_role_arn       = aws_iam_role.ecs_execution.arn
  task_role_arn            = aws_iam_role.ecs_task.arn

  container_definitions = jsonencode([{
    name  = "mc-worker"
    image = "${aws_ecr_repository.mc_worker.repository_url}:lab-latest"
    essential = true
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = "/ecs/${var.name_prefix}"
        awslogs-region        = var.aws_region
        awslogs-stream-prefix = "worker"
      }
    }
  }])

  tags = local.common_tags
}

resource "aws_ecs_service" "chunk_workers" {
  name            = "${var.name_prefix}-mc-workers"
  cluster         = aws_ecs_cluster.workers.id
  task_definition = aws_ecs_task_definition.worker.arn
  desired_count   = var.ecs_prewarm_count
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = [aws_subnet.batch_a.id]
    security_groups  = [aws_security_group.batch_workers.id]
    assign_public_ip = false
  }

  tags = local.common_tags
}

resource "aws_cloudwatch_log_group" "ecs" {
  name              = "/ecs/${var.name_prefix}"
  retention_in_days = 7
  tags              = local.common_tags
}

resource "aws_iam_role_policy" "ecs_sqs_consume" {
  name = "SqsConsumeChunks"
  role = aws_iam_role.ecs_task.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"]
      Resource = aws_sqs_queue.chunks.arn
    }]
  })
}