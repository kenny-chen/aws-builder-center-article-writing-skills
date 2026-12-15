variable "aws_region" {
  description = "Lab Region (article Table 4)"
  type        = string
  default     = "ap-northeast-1"
}

variable "project" {
  description = "Tag value for cleanup filter"
  type        = string
  default     = "article-0002"
}

variable "vpc_cidr" {
  type    = string
  default = "10.0.0.0/16"
}

variable "hot_az" {
  description = "Stacks A/B strategy + gateway; Stack C strategy + gateway"
  type        = string
  default     = "ap-northeast-1a"
}

variable "cross_az" {
  description = "Stack C feed handler only"
  type        = string
  default     = "ap-northeast-1c"
}

variable "kinesis_stream_name" {
  type    = string
  default = "hft-ticks-lab"
}

variable "placement_group_name" {
  type    = string
  default = "hft-lab-cluster"
}