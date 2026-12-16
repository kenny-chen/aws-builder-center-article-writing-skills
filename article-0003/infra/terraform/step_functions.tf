# Stack M — Distributed Map state machine (S3 item source, 128-wide fan-out, reducer pass).

resource "aws_sfn_state_machine" "map_mc" {
  name     = "${var.name_prefix}-mc-map"
  role_arn = aws_iam_role.sfn.arn

  definition = jsonencode({
    Comment = "${var.name_prefix} path-chunk Map on Fargate; reducer merges Parquet on S3"
    StartAt = "MapChunks"
    States = {
      MapChunks = {
        Type           = "Map"
        ItemsPath      = "$.chunk_uris"
        MaxConcurrency = 128
        ItemProcessor = {
          ProcessorConfig = { Mode = "DISTRIBUTED", ExecutionType = "STANDARD" }
          StartAt         = "RunWorker"
          States = {
            RunWorker = {
              Type     = "Task"
              Resource = "arn:aws:states:::ecs:runTask.sync"
              Parameters = {
                Cluster        = aws_ecs_cluster.workers.arn
                TaskDefinition = aws_ecs_task_definition.worker.arn
                LaunchType     = "FARGATE"
                NetworkConfiguration = {
                  AwsvpcConfiguration = {
                    Subnets        = [aws_subnet.batch_a.id]
                    SecurityGroups = [aws_security_group.batch_workers.id]
                    AssignPublicIp = "DISABLED"
                  }
                }
              }
              End = true
            }
          }
        }
        ResultWriter = {
          Resource = "arn:aws:states:::s3:putObject"
          Parameters = {
            Bucket = aws_s3_bucket.paths.bucket
            Prefix = "runs/map-writer/"
          }
        }
        Next = "ReducePortfolio"
      }
      ReducePortfolio = {
        Type     = "Task"
        Resource = "arn:aws:states:::lambda:invoke"
        Parameters = {
          FunctionName = "${var.name_prefix}-map-reducer"
          Payload = {
            "bucket"            = aws_s3_bucket.paths.bucket
            "merged_key_prefix" = "runs/"
          }
        }
        End = true
      }
    }
  })

  tags = local.common_tags
}