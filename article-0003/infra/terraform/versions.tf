terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # backend "s3" { } # configure per lab account
}

provider "aws" {
  default_tags {
    tags = {
      Project = "article-0003"
    }
  }
}