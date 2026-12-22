variable "routing_phone_number" {
  description = "Whether to claim a US phone number. This starts a daily charge. Calls and callbacks need a number."
  type        = bool
  default     = false
}

variable "routing_phone_number_linked" {
  description = "Whether the claimed number reaches the main flow. Set to false between demos, so that nobody can run up call charges."
  type        = bool
  default     = true
}

variable "routing_flow_logs" {
  description = "Whether to log each step of a call, for troubleshooting. The logs hold what the flows look up and save, such as names and phone numbers."
  type        = bool
  default     = false
}

variable "routing_hold_music" {
  description = "Name of the prompt played on hold. The default comes with every instance. Set to null for spoken messages only."
  type        = string
  default     = "Music_Pop_ThisAndThatIsLife_Inst.wav"
}
