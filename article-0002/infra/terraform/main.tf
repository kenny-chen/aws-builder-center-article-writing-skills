locals {
  common_tags = {
    Project = var.project
  }
}

resource "aws_vpc" "lab" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true
  tags                 = merge(local.common_tags, { Name = "${var.project}-vpc" })
}

resource "aws_subnet" "hot" {
  vpc_id            = aws_vpc.lab.id
  cidr_block        = cidrsubnet(var.vpc_cidr, 8, 1)
  availability_zone = var.hot_az
  tags              = merge(local.common_tags, { Name = "${var.project}-private-hot" })
}

resource "aws_subnet" "cross" {
  vpc_id            = aws_vpc.lab.id
  cidr_block        = cidrsubnet(var.vpc_cidr, 8, 49)
  availability_zone = var.cross_az
  tags              = merge(local.common_tags, { Name = "${var.project}-private-cross" })
}

resource "aws_security_group" "tick_mesh" {
  name        = "${var.project}-tick-mesh"
  description = "TCP 5000 feed and 5001 gateway ACK between lab roles only"
  vpc_id      = aws_vpc.lab.id

  ingress {
    description = "Synthetic feed"
    from_port   = 5000
    to_port     = 5000
    protocol    = "tcp"
    self        = true
  }

  ingress {
    description = "Mock order ACK"
    from_port   = 5001
    to_port     = 5001
    protocol    = "tcp"
    self        = true
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = [var.vpc_cidr]
  }

  tags = local.common_tags
}

resource "aws_ec2_placement_group" "cluster" {
  name     = var.placement_group_name
  strategy = "cluster"
  tags     = local.common_tags
}

resource "aws_kinesis_stream" "ticks" {
  name             = var.kinesis_stream_name
  shard_count      = 1
  retention_period = 24
  tags             = local.common_tags
}

resource "aws_security_group" "endpoints" {
  name        = "${var.project}-endpoints"
  description = "HTTPS from lab instances to interface endpoints"
  vpc_id      = aws_vpc.lab.id

  ingress {
    from_port       = 443
    to_port         = 443
    protocol        = "tcp"
    security_groups = [aws_security_group.tick_mesh.id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = local.common_tags
}

resource "aws_vpc_endpoint" "ssm" {
  vpc_id              = aws_vpc.lab.id
  service_name        = "com.amazonaws.${var.aws_region}.ssm"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = [aws_subnet.hot.id, aws_subnet.cross.id]
  security_group_ids  = [aws_security_group.endpoints.id]
  private_dns_enabled = true
  tags                = local.common_tags
}

resource "aws_vpc_endpoint" "ssmmessages" {
  vpc_id              = aws_vpc.lab.id
  service_name        = "com.amazonaws.${var.aws_region}.ssmmessages"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = [aws_subnet.hot.id, aws_subnet.cross.id]
  security_group_ids  = [aws_security_group.endpoints.id]
  private_dns_enabled = true
  tags                = local.common_tags
}

resource "aws_vpc_endpoint" "ec2messages" {
  vpc_id              = aws_vpc.lab.id
  service_name        = "com.amazonaws.${var.aws_region}.ec2messages"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = [aws_subnet.hot.id, aws_subnet.cross.id]
  security_group_ids  = [aws_security_group.endpoints.id]
  private_dns_enabled = true
  tags                = local.common_tags
}

resource "aws_vpc_endpoint" "monitoring" {
  vpc_id              = aws_vpc.lab.id
  service_name        = "com.amazonaws.${var.aws_region}.monitoring"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = [aws_subnet.hot.id, aws_subnet.cross.id]
  security_group_ids  = [aws_security_group.endpoints.id]
  private_dns_enabled = true
  tags                = local.common_tags
}

resource "aws_vpc_endpoint" "kinesis_streams" {
  vpc_id              = aws_vpc.lab.id
  service_name        = "com.amazonaws.${var.aws_region}.kinesis-streams"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = [aws_subnet.hot.id, aws_subnet.cross.id]
  security_group_ids  = [aws_security_group.endpoints.id]
  private_dns_enabled = true
  tags                = local.common_tags
}