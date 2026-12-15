resource "aws_iam_role" "hft_lab_instance" {
  name = "HftLabInstanceRole"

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

resource "aws_iam_role_policy_attachment" "ssm_core" {
  role       = aws_iam_role.hft_lab_instance.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "cloudwatch_ticks" {
  name = "PutMetricDataTickToTradeMicros"
  role = aws_iam_role.hft_lab_instance.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "cloudwatch:PutMetricData"
      Resource = "*"
      Condition = {
        StringEquals = {
          "cloudwatch:namespace" = "TickToTradeMicros"
        }
      }
    }]
  })
}

resource "aws_iam_instance_profile" "hft_lab" {
  name = "HftLabInstanceProfile"
  role = aws_iam_role.hft_lab_instance.name
  tags = local.common_tags
}