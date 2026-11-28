// Application Gateway WAF_v2 – the only public entry point of the pilot.
// Path routing:  /api/*            -> backend         (FastAPI, port 8000)
//                /gateway/*, /sim/* -> eudamed-gateway (FastAPI, port 8100)
//                /* (default)      -> frontend        (nginx)
param location string
param tags object
param name string
param wafPolicyName string
param publicIpName string
param dnsLabel string
param subnetId string
param identityId string
param logAnalyticsWorkspaceId string

@description('If true, HTTPS listener (443) with certificate from Key Vault + HTTP->HTTPS redirect. If false, HTTP only (local tests).')
param enableHttps bool = true
@description('Versionless Key Vault secret id of the TLS certificate (e.g. https://kv.vault.azure.net/secrets/appgw-tls).')
#disable-next-line secure-secrets-in-params // a Key Vault secret URI, not a secret value
param sslCertificateSecretId string = ''
@description('Alternative to Key Vault: base64 PFX (self-signed pilot certificate from the preprovision hook). Used when set.')
@secure()
param sslCertificateData string = ''
@secure()
param sslCertificatePassword string = ''

param frontendFqdn string
param backendFqdn string
param gatewayFqdn string
param frontendHealthPath string = '/'
param backendHealthPath string = '/api/health'
param gatewayHealthPath string = '/health'

@allowed([
  'Prevention'
  'Detection'
])
param wafMode string = 'Prevention'
@description('If non-empty, /sim/admin* is only reachable from these source IP ranges (CIDR). Empty = not restricted (demo).')
param simAdminAllowedIpRanges array = []
@description('If true, the WAF blocks /gateway*, /sim* and /api/integration* from the internet (403). Internal ACA traffic does not pass the AppGW and is unaffected.')
param blockPublicIntegrationPaths bool = false
param minCapacity int = 1
param maxCapacity int = 2

var agwId = resourceId('Microsoft.Network/applicationGateways', name)

resource publicIp 'Microsoft.Network/publicIPAddresses@2024-05-01' = {
  name: publicIpName
  location: location
  tags: tags
  sku: {
    name: 'Standard'
  }
  properties: {
    publicIPAllocationMethod: 'Static'
    dnsSettings: {
      domainNameLabel: dnsLabel
    }
  }
}

var simAdminRule = [
  {
    name: 'RestrictSimulatorAdmin'
    priority: 10
    ruleType: 'MatchRule'
    action: 'Block'
    state: 'Enabled'
    matchConditions: [
      {
        matchVariables: [
          {
            variableName: 'RequestUri'
          }
        ]
        operator: 'BeginsWith'
        negationConditon: false
        matchValues: [
          '/sim/admin'
        ]
        transforms: [
          'Lowercase'
        ]
      }
      {
        matchVariables: [
          {
            variableName: 'RemoteAddr'
          }
        ]
        operator: 'IPMatch'
        negationConditon: true
        matchValues: simAdminAllowedIpRanges
      }
    ]
  }
]

var blockIntegrationRule = [
  {
    name: 'BlockPublicIntegrationPaths'
    priority: 5
    ruleType: 'MatchRule'
    action: 'Block'
    state: 'Enabled'
    matchConditions: [
      {
        matchVariables: [
          {
            variableName: 'RequestUri'
          }
        ]
        // any path segment, not just the prefix: the gateway routes //sim, /./sim and /%2e/sim like /sim
        operator: 'Regex'
        negationConditon: false
        matchValues: [
          '^[^?]*/(gateway|sim|integration)(/|\\?|$)'
        ]
        transforms: [
          'UrlDecode'
          'Lowercase'
        ]
      }
    ]
  }
]

var wafCustomRules = concat(
  blockPublicIntegrationPaths ? blockIntegrationRule : [],
  empty(simAdminAllowedIpRanges) ? [] : simAdminRule
)

var wafFreeTextArgs = [
  { op: 'Equals', name: 'changes.rationale' }
  { op: 'Equals', name: 'justification' }
  { op: 'Equals', name: 'comment' }
  { op: 'Equals', name: 'narrative' }
  { op: 'Equals', name: 'documentText' }
  { op: 'StartsWith', name: 'sections' }
]

var wafFreeTextExclusions = [for f in wafFreeTextArgs: {
  matchVariable: 'RequestArgNames'
  selectorMatchOperator: f.op
  selector: f.name
  exclusionManagedRuleSets: [
    {
      ruleSetType: 'Microsoft_DefaultRuleSet'
      ruleSetVersion: '2.1'
      ruleGroups: [
        { ruleGroupName: 'SQLI' }
        { ruleGroupName: 'MS-ThreatIntel-SQLI' }
      ]
    }
  ]
}]

// Signal titles may quote rumours or product claims in single quotes; the quote pair matched 942110 and 99031001
// and blocked a legitimate social-media signal (sample S08). Excludes only these two rules, only for 'title'.
var wafTitleExclusion = [
  {
    matchVariable: 'RequestArgNames'
    selectorMatchOperator: 'Equals'
    selector: 'title'
    exclusionManagedRuleSets: [
      {
        ruleSetType: 'Microsoft_DefaultRuleSet'
        ruleSetVersion: '2.1'
        ruleGroups: [
          {
            ruleGroupName: 'SQLI'
            rules: [ { ruleId: '942110' } ]
          }
          {
            ruleGroupName: 'MS-ThreatIntel-SQLI'
            rules: [ { ruleId: '99031001' } ]
          }
        ]
      }
    ]
  }
]

resource wafPolicy 'Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies@2024-05-01' = {
  name: wafPolicyName
  location: location
  tags: tags
  properties: {
    policySettings: {
      state: 'Enabled'
      mode: wafMode
      requestBodyCheck: true
      requestBodyEnforcement: true
      requestBodyInspectLimitInKB: 128
      maxRequestBodySizeInKb: 2000
      fileUploadEnforcement: true
      fileUploadLimitInMb: 100
    }
    customRules: wafCustomRules
    managedRules: {
      managedRuleSets: [
        {
          ruleSetType: 'Microsoft_DefaultRuleSet'
          ruleSetVersion: '2.1'
        }
        {
          ruleSetType: 'Microsoft_BotManagerRuleSet'
          ruleSetVersion: '1.1'
        }
      ]
      // Free-text clinical/regulatory fields carry Markdown ('## heading', '--', quotes) that matches SQLi
      // heuristics (e.g. 942440 'SQL Comment Sequence'); the backend uses parameterised SQL only.
      exclusions: concat(wafFreeTextExclusions, wafTitleExclusion)
    }
  }
}

var backends = [
  {
    key: 'frontend'
    fqdn: frontendFqdn
    probePath: frontendHealthPath
    timeout: 30
  }
  {
    key: 'backend'
    fqdn: backendFqdn
    probePath: backendHealthPath
    // agent runs / document upload can take longer
    timeout: 180
  }
  {
    key: 'gateway'
    fqdn: gatewayFqdn
    probePath: gatewayHealthPath
    timeout: 120
  }
]

var listenerName = enableHttps ? 'listener-https' : 'listener-http'

var httpsListeners = [
  {
    name: 'listener-https'
    properties: {
      frontendIPConfiguration: {
        id: '${agwId}/frontendIPConfigurations/public-fe'
      }
      frontendPort: {
        id: '${agwId}/frontendPorts/port-443'
      }
      protocol: 'Https'
      sslCertificate: {
        id: '${agwId}/sslCertificates/tls-cert'
      }
      requireServerNameIndication: false
    }
  }
]

var httpListener = [
  {
    name: 'listener-http'
    properties: {
      frontendIPConfiguration: {
        id: '${agwId}/frontendIPConfigurations/public-fe'
      }
      frontendPort: {
        id: '${agwId}/frontendPorts/port-80'
      }
      protocol: 'Http'
    }
  }
]

var pathRoutingRule = [
  {
    name: 'rule-path-routing'
    properties: {
      ruleType: 'PathBasedRouting'
      priority: 100
      httpListener: {
        id: '${agwId}/httpListeners/${listenerName}'
      }
      urlPathMap: {
        id: '${agwId}/urlPathMaps/pms-paths'
      }
    }
  }
]

var redirectRule = [
  {
    name: 'rule-http-to-https'
    properties: {
      ruleType: 'Basic'
      priority: 200
      httpListener: {
        id: '${agwId}/httpListeners/listener-http'
      }
      redirectConfiguration: {
        id: '${agwId}/redirectConfigurations/http-to-https'
      }
    }
  }
]

resource appGateway 'Microsoft.Network/applicationGateways@2024-05-01' = {
  name: name
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${identityId}': {}
    }
  }
  properties: {
    sku: {
      name: 'WAF_v2'
      tier: 'WAF_v2'
    }
    autoscaleConfiguration: {
      minCapacity: minCapacity
      maxCapacity: maxCapacity
    }
    enableHttp2: true
    firewallPolicy: {
      id: wafPolicy.id
    }
    sslPolicy: {
      policyType: 'Predefined'
      policyName: 'AppGwSslPolicy20220101'
    }
    gatewayIPConfigurations: [
      {
        name: 'gw-ipconfig'
        properties: {
          subnet: {
            id: subnetId
          }
        }
      }
    ]
    frontendIPConfigurations: [
      {
        name: 'public-fe'
        properties: {
          publicIPAddress: {
            id: publicIp.id
          }
        }
      }
    ]
    frontendPorts: [
      {
        name: 'port-80'
        properties: {
          port: 80
        }
      }
      {
        name: 'port-443'
        properties: {
          port: 443
        }
      }
    ]
    sslCertificates: enableHttps
      ? [
          {
            name: 'tls-cert'
            properties: empty(sslCertificateData)
              ? {
                  keyVaultSecretId: sslCertificateSecretId
                }
              : {
                  data: sslCertificateData
                  password: sslCertificatePassword
                }
          }
        ]
      : []
    backendAddressPools: [
      for b in backends: {
        name: 'pool-${b.key}'
        properties: {
          backendAddresses: [
            {
              fqdn: b.fqdn
            }
          ]
        }
      }
    ]
    probes: [
      for b in backends: {
        name: 'probe-${b.key}'
        properties: {
          protocol: 'Https'
          path: b.probePath
          interval: 30
          timeout: 30
          unhealthyThreshold: 3
          pickHostNameFromBackendHttpSettings: true
          match: {
            statusCodes: [
              '200-399'
            ]
          }
        }
      }
    ]
    // Container Apps ingress terminates TLS with a trusted (Microsoft) certificate on <app>.<env-domain>;
    // App Gateway re-encrypts and sends the app FQDN as host header (required by ACA ingress routing).
    backendHttpSettingsCollection: [
      for b in backends: {
        name: 'hs-${b.key}'
        properties: {
          protocol: 'Https'
          port: 443
          cookieBasedAffinity: 'Disabled'
          pickHostNameFromBackendAddress: true
          requestTimeout: b.timeout
          probe: {
            id: '${agwId}/probes/probe-${b.key}'
          }
        }
      }
    ]
    httpListeners: enableHttps ? concat(httpsListeners, httpListener) : httpListener
    urlPathMaps: [
      {
        name: 'pms-paths'
        properties: {
          defaultBackendAddressPool: {
            id: '${agwId}/backendAddressPools/pool-frontend'
          }
          defaultBackendHttpSettings: {
            id: '${agwId}/backendHttpSettingsCollection/hs-frontend'
          }
          pathRules: [
            {
              name: 'api'
              properties: {
                paths: [
                  '/api'
                  '/api/*'
                ]
                backendAddressPool: {
                  id: '${agwId}/backendAddressPools/pool-backend'
                }
                backendHttpSettings: {
                  id: '${agwId}/backendHttpSettingsCollection/hs-backend'
                }
              }
            }
            {
              name: 'eudamed-gateway'
              properties: {
                paths: [
                  '/gateway/*'
                  '/sim/*'
                ]
                backendAddressPool: {
                  id: '${agwId}/backendAddressPools/pool-gateway'
                }
                backendHttpSettings: {
                  id: '${agwId}/backendHttpSettingsCollection/hs-gateway'
                }
              }
            }
          ]
        }
      }
    ]
    redirectConfigurations: enableHttps
      ? [
          {
            name: 'http-to-https'
            properties: {
              redirectType: 'Permanent'
              targetListener: {
                id: '${agwId}/httpListeners/listener-https'
              }
              includePath: true
              includeQueryString: true
            }
          }
        ]
      : []
    requestRoutingRules: enableHttps ? concat(pathRoutingRule, redirectRule) : pathRoutingRule
  }
}

resource diag 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: appGateway
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    // resource-specific tables: AGWAccessLogs, AGWFirewallLogs, AGWPerformanceLogs
    logAnalyticsDestinationType: 'Dedicated'
    logs: [
      {
        categoryGroup: 'allLogs'
        enabled: true
      }
    ]
    metrics: [
      {
        category: 'AllMetrics'
        enabled: true
      }
    ]
  }
}

output appGatewayId string = appGateway.id
output publicIpAddress string = publicIp.properties.ipAddress
output fqdn string = publicIp.properties.dnsSettings.fqdn
output wafPolicyId string = wafPolicy.id
