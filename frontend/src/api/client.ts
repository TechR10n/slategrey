import type {
  ApproveResponse,
  CompanySummary,
  EngineeringTelemetry,
  ImpactPreview,
  LineagePayload,
  PlaybookReuseReport,
  WorkspacePayload,
} from '../types/workspace'

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    ...((init?.headers as Record<string, string> | undefined) ?? {}),
  }
  if (init?.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }
  const resp = await fetch(url, {
    ...init,
    headers,
  })
  if (!resp.ok) {
    let detail = `${resp.status} ${resp.statusText}`
    try {
      const body = await resp.json()
      if (body?.detail) {
        detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
      }
    } catch {
      // ignore json parse failure
    }
    throw new Error(detail)
  }
  return (await resp.json()) as T
}

export const api = {
  listCompanies(): Promise<{ companies: CompanySummary[] }> {
    return requestJson('/api/companies')
  },

  getWorkspace(companyId: string, autoStart = false): Promise<WorkspacePayload> {
    const qs = autoStart ? '?auto_start=true' : ''
    return requestJson(`/api/companies/${encodeURIComponent(companyId)}/workspace${qs}`)
  },

  startCompanyRun(companyId: string): Promise<WorkspacePayload> {
    return requestJson(`/api/companies/${encodeURIComponent(companyId)}/runs/start`, {
      method: 'POST',
    })
  },

  previewMapping(
    runId: string,
    payload: {
      account_buckets: Record<string, string>
      customer_aliases: Record<string, string>
      policy: Record<string, string>
    },
  ): Promise<ImpactPreview> {
    return requestJson(`/api/runs/${encodeURIComponent(runId)}/preview`, {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  approveMapping(
    runId: string,
    payload: {
      approver: string
      account_buckets: Record<string, string>
      customer_aliases: Record<string, string>
      policy: Record<string, string>
    },
  ): Promise<ApproveResponse> {
    return requestJson(`/api/runs/${encodeURIComponent(runId)}/approve`, {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  getLineage(companyId: string, kpiId: string, period?: string): Promise<LineagePayload> {
    const params = new URLSearchParams({ kpi_id: kpiId })
    if (period) {
      params.set('period', period)
    }
    return requestJson(
      `/api/companies/${encodeURIComponent(companyId)}/lineage?${params.toString()}`,
    )
  },

  runAcquisition2Playbook(): Promise<PlaybookReuseReport> {
    return requestJson('/api/playbook/acquisition-2', { method: 'POST' })
  },

  memoDownloadUrl(companyId: string): string {
    return `/api/companies/${encodeURIComponent(companyId)}/memo.md`
  },

  getEngineeringTelemetry(runId?: string): Promise<EngineeringTelemetry> {
    const qs = runId ? `?run_id=${encodeURIComponent(runId)}` : ''
    return requestJson(`/api/engineering/telemetry${qs}`)
  },

  async probeMcp(method: string, params: Record<string, unknown> = {}): Promise<{
    protocolVersion: string | null
    sessionMode: string | null
    body: unknown
  }> {
    const resp = await fetch('/mcp', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ jsonrpc: '2.0', id: `eng-${Date.now()}`, method, params }),
    })
    const body = await resp.json()
    return {
      protocolVersion: resp.headers.get('MCP-Protocol-Version'),
      sessionMode: resp.headers.get('X-MCP-Session-Mode'),
      body,
    }
  },
}
