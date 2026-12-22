variable "routing_busy_queue_size" {
  description = "How many contacts must be waiting in a queue before new callers are offered a callback up front."
  type        = number
  default     = 3

  validation {
    condition     = var.routing_busy_queue_size >= 1 && floor(var.routing_busy_queue_size) == var.routing_busy_queue_size
    error_message = "Use a whole number of 1 or more."
  }
}

variable "routing_caller_id_number_id" {
  description = "ID of a phone number claimed in the instance, shown to customers on callbacks. Callbacks cannot be dialed without a claimed number."
  type        = string
  default     = null
}

variable "routing_hold_music" {
  description = "Name of the prompt played on hold. The default comes with every instance. Set to null for spoken messages only."
  type        = string
  default     = "Music_Pop_ThisAndThatIsLife_Inst.wav"
}
