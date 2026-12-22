# Supervisor view, part 4: the live dashboard and the recall surge alarm.

locals {
  insights_namespace    = "CrunchCo/Insights"
  insights_queue_groups = ["Orders", "Recall", "Support", "VIP"]
  # Spanish callers have their own queues. The "Callers right now" panel and
  # the CrunchCo metrics combine each pair; the Amazon Connect metrics do not.
  insights_queue_names = flatten([for group in local.insights_queue_groups : [group, "${group} ES"]])

  insights_queue_colors = {
    Orders  = "#257de0"
    Recall  = "#f47230"
    Support = "#00b894"
    VIP     = "#f2a600"
  }

  insights_dashboard = {
    start          = "-PT30M"
    periodOverride = "inherit"
    widgets = [
      {
        type = "text", x = 0, y = 0, width = 24, height = 2
        properties = {
          markdown = join("\n", [
            "# Crunch Co. supervisor view",
            "Set auto refresh to 10 seconds during a demo. Callers marked *simulated* come from `demo/recall-surge/play.py`. [Open Amazon Connect](${local.insights_connect_url})",
          ])
        }
      },
      {
        type = "custom", x = 0, y = 2, width = 24, height = 11
        properties = {
          title    = "Callers right now"
          endpoint = aws_lambda_function.insights_widget.arn
          updateOn = { refresh = true, resize = false, timeRange = false }
        }
      },
      {
        type = "metric", x = 0, y = 13, width = 18, height = 4
        properties = {
          title                = "Last 30 minutes"
          region               = var.aws_region
          view                 = "singleValue"
          stat                 = "Sum"
          period               = 60
          setPeriodToTimeRange = true
          metrics = concat([
            for tile in [
              { metric = "SafetyReports", label = "May be sick", color = "#b3261e" },
              { metric = "UpsetCallers", label = "Upset callers", color = "#b35c00" },
              { metric = "ManagerRequests", label = "Asked for a manager", color = "#b35c00" },
              { metric = "Recovered", label = "Calmed down", color = "#1d6b36" },
              { metric = "Abandoned", label = "Hung up waiting", color = "#5b6b7f" },
              { metric = "FollowUpsNeeded", label = "Call back today", color = "#b35c00" },
              ] : [{
                expression = "SUM(SEARCH('{${local.insights_namespace},Queue} MetricName=\"${tile.metric}\"', 'Sum', 60))"
                id         = lower(tile.metric)
                label      = tile.label
                color      = tile.color
            }]
            ], [[{
              expression = "100 * SUM(SEARCH('{${local.insights_namespace},Queue} MetricName=\"SelfServed\"', 'Sum', 60)) / SUM(SEARCH('{${local.insights_namespace},Queue} MetricName=\"Ended\"', 'Sum', 60))"
              id         = "assistantshare"
              label      = "Resolved by the assistant, %"
              color      = "#2374ab"
          }]])
        }
      },
      {
        type = "alarm", x = 18, y = 13, width = 6, height = 4
        properties = {
          title  = "Recall surge"
          alarms = [aws_cloudwatch_metric_alarm.recall_surge.arn]
        }
      },
      {
        type = "metric", x = 0, y = 17, width = 12, height = 6
        properties = {
          title  = "Calls joining each queue, per minute"
          region = var.aws_region
          view   = "timeSeries"
          stat   = "Sum"
          period = 60
          yAxis  = { left = { min = 0 } }
          metrics = [
            for group in local.insights_queue_groups :
            [local.insights_namespace, "Queued", "Queue", group, { label = group, color = local.insights_queue_colors[group] }]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 17, width = 12, height = 6
        properties = {
          title       = "Average wait before an agent answers, in seconds"
          region      = var.aws_region
          view        = "timeSeries"
          stat        = "Average"
          period      = 60
          yAxis       = { left = { min = 0 } }
          annotations = { horizontal = [{ value = 120, label = "Goal: under 2 minutes", color = "#b3261e" }] }
          metrics = [
            for group in local.insights_queue_groups :
            [local.insights_namespace, "WaitSeconds", "Queue", group, { label = group, color = local.insights_queue_colors[group] }]
          ]
        }
      },
      {
        type = "metric", x = 0, y = 23, width = 12, height = 6
        properties = {
          title  = "People waiting, from Amazon Connect (real calls only)"
          region = var.aws_region
          view   = "timeSeries"
          stat   = "Maximum"
          period = 60
          yAxis  = { left = { min = 0 } }
          metrics = [
            for name in local.insights_queue_names :
            ["AWS/Connect", "QueueSize", "InstanceId", aws_connect_instance.this.id, "MetricGroup", "Queue", "QueueName", name, { label = name }]
          ]
        }
      },
      {
        type = "metric", x = 12, y = 23, width = 12, height = 6
        properties = {
          title  = "Calls in progress and missed, from Amazon Connect (real calls only)"
          region = var.aws_region
          view   = "timeSeries"
          period = 60
          yAxis  = { left = { min = 0 } }
          metrics = [
            ["AWS/Connect", "ConcurrentCalls", "InstanceId", aws_connect_instance.this.id, "MetricGroup", "VoiceCalls", { stat = "Maximum", label = "In progress" }],
            ["AWS/Connect", "MissedCalls", "InstanceId", aws_connect_instance.this.id, "MetricGroup", "VoiceCalls", { stat = "Sum", label = "Missed by agents" }],
            ["AWS/Connect", "CallRecordingUploadError", "InstanceId", aws_connect_instance.this.id, "MetricGroup", "CallRecordings", { stat = "Sum", label = "Recordings not saved" }],
          ]
        }
      },
    ]
  }
}

resource "aws_cloudwatch_dashboard" "supervisor" {
  dashboard_name = "crunch-supervisor"
  dashboard_body = jsonencode(local.insights_dashboard)
}

resource "aws_cloudwatch_metric_alarm" "recall_surge" {
  alarm_name          = "crunch-recall-surge"
  alarm_description   = "Recall calls are arriving faster than usual. Move agents to the Recall queues."
  namespace           = local.insights_namespace
  metric_name         = "Queued"
  dimensions          = { Queue = "Recall" }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  threshold           = var.recall_surge_calls
  comparison_operator = "GreaterThanOrEqualToThreshold"
  treat_missing_data  = "notBreaching"
}
