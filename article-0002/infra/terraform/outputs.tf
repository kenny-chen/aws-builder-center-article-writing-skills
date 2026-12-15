output "vpc_id" {
  value = aws_vpc.lab.id
}

output "subnet_hot_id" {
  value = aws_subnet.hot.id
}

output "subnet_cross_id" {
  value = aws_subnet.cross.id
}

output "placement_group_name" {
  value = aws_ec2_placement_group.cluster.name
}

output "tick_mesh_security_group_id" {
  value = aws_security_group.tick_mesh.id
}

output "instance_profile_name" {
  value = aws_iam_instance_profile.hft_lab.name
}

output "kinesis_stream_name" {
  value = aws_kinesis_stream.ticks.name
}