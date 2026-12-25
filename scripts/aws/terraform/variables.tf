variable "aws_region" {
  description = "AWS region for the EC2 instance and artifact bucket."
  type        = string
  default     = "us-east-1"
}

variable "jar_path" {
  description = "Absolute path to the packaged Spring Boot JAR, including the static UI."
  type        = string

  validation {
    condition     = fileexists(var.jar_path)
    error_message = "Build ai-stock with mvn -pl ai-stock package before planning or applying."
  }
}

variable "instance_type" {
  description = "An x86_64 EC2 instance type. Increase this as the application grows."
  type        = string
  default     = "t3.micro"
}
