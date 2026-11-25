// Alert rules (Concept §9): deadline >= 90 % consumed, gateway failures, agent failures (fail-safe -> manual review).
param location string
param tags object
param namePrefix string
param logAnalyticsWorkspaceId string
@description('Optional e-mail receiver for the action group (PRRC / on-call). Empty = no e-mail receiver.')
param alertEmail string = ''

resource actionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: '${namePrefix}-ag-pms'
  location: 'global'
  tags: tags
  properties: {
    groupShortName: 'pms-alerts'
    enabled: true
    emailReceivers: empty(alertEmail)
      ? []
      : [
          {
            name: 'pms-oncall'
            emailAddress: alertEmail
            useCommonAlertSchema: true
          }
        ]
  }
}

var alerts = [
  {
    name: 'deadline-90pct'
    displayName: 'PMS: Meldefrist zu >= 90 % verbraucht'
    description: 'Deadline-Watch-Agent hat eine kritische Eskalation (>= 90 % der Frist nach Art. 87 MDR) gemeldet.'
    severity: 0
    frequency: 'PT15M'
    window: 'PT30M'
    query: '''
union isfuzzy=true
(AppMetrics | where Name == "deadline_escalations_total" and toint(Properties["level"]) >= 90 | project TimeGenerated, Value = Sum),
(AppTraces | where Properties["event"] == "deadline.escalation" and toint(Properties["level"]) >= 90 | project TimeGenerated, Value = 1.0)
| summarize Escalations = sum(Value)
| where Escalations > 0
'''
  }
  {
    name: 'gateway-failures'
    displayName: 'PMS: EUDAMED-Gateway Fehler (ackCode ERROR / 5xx)'
    description: 'Submissions mit ackCode ERROR oder Server-Fehler im eudamed-gateway.'
    severity: 1
    frequency: 'PT5M'
    window: 'PT15M'
    query: '''
union isfuzzy=true
(AppMetrics | where Name == "gateway_ack_total" and tostring(Properties["ack_code"]) == "ERROR" | project TimeGenerated, Value = Sum),
(AppRequests | where AppRoleName has "gateway" and toint(ResultCode) >= 500 | project TimeGenerated, Value = 1.0),
(AppDependencies | where AppRoleName has "gateway" and Success == false | project TimeGenerated, Value = 1.0)
| summarize Failures = sum(Value)
| where Failures > 0
'''
  }
  {
    name: 'agent-failures'
    displayName: 'PMS: Agenten-Ausfall (Fail-safe manuelle Bewertung)'
    description: 'Fehlgeschlagene Foundry-Agenten-Runs. Betroffene Fälle gehen in die manuelle Bewertung.'
    severity: 2
    frequency: 'PT5M'
    window: 'PT15M'
    query: '''
union isfuzzy=true
(AppDependencies | where (Name startswith "invoke_agent" or isnotempty(Properties["gen_ai.agent.name"])) and Success == false | project TimeGenerated, Value = 1.0),
(AppMetrics | where Name == "agent_failures_total" | project TimeGenerated, Value = Sum)
| summarize Failures = sum(Value)
| where Failures > 0
'''
  }
]

resource rules 'Microsoft.Insights/scheduledQueryRules@2023-12-01' = [
  for a in alerts: {
    name: '${namePrefix}-alert-${a.name}'
    location: location
    tags: tags
    properties: {
      displayName: a.displayName
      description: a.description
      severity: a.severity
      enabled: true
      evaluationFrequency: a.frequency
      windowSize: a.window
      scopes: [
        logAnalyticsWorkspaceId
      ]
      criteria: {
        allOf: [
          {
            query: a.query
            timeAggregation: 'Count'
            operator: 'GreaterThan'
            threshold: 0
            failingPeriods: {
              numberOfEvaluationPeriods: 1
              minFailingPeriodsToAlert: 1
            }
          }
        ]
      }
      autoMitigate: true
      // tables (AppMetrics, AGW*) only exist after first telemetry ingestion
      skipQueryValidation: true
      actions: {
        actionGroups: [
          actionGroup.id
        ]
      }
    }
  }
]

output actionGroupId string = actionGroup.id
