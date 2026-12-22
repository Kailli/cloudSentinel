import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';

type Resource = { id: number; name: string; kind: string; environment: string; enabled: boolean; simulated: boolean; target: string | null };
type Check = { id: number; resource_id: number; checked_at: string; latency_ms: number; status_code: number | null; healthy: boolean; reason: string };
type Incident = { id: number; resource_id: number; state: string; severity: string; rule: string; evidence: Record<string, unknown>; first_seen: string };
type Overview = { resources: number; http_healthy: number; http_unhealthy: number; reporting_agents: number; active_incidents: number };
type Account = { username: string; role: string };
type Report = { hours: number; availability_percent: number | null; checks: number; successful: number };
type Notification = { id: number; incident_id: number; kind: string; channel: string; status: string; severity: string; created_at: string };
type Anomaly = { id: number; resource_id: number; model_version: string; score: number; threshold: number; observed_at: string };
type Scenario = { id: string; name: string };
type Finding = { heading: string; items: string[] };
type Detail = { incident: Incident; events: { action: string; detail: string | null; created_at: string }[] };

const navigation = [
  ['Overview', '◫'], ['Infrastructure', '▣'], ['API monitoring', '⌁'], ['Databases', '▤'],
  ['Containers', '□'], ['Metrics', '▥'], ['Incidents', '◇'], ['Alerts', '◷'], ['AI analysis', '✧'],
  ['Reports', '≋'], ['Demo', '▶'],
];
const stamp = (value: string) => new Date(value.endsWith('Z') || /[+-]\d\d:\d\d$/.test(value) ? value : value + 'Z').toLocaleString();

class APIError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function api<T>(path: string, token = '', body?: unknown): Promise<T> {
  const response = await fetch('/api/v1' + path, {
    headers: {
      ...(token ? { Authorization: 'Bearer ' + token } : {}),
      ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
    },
    ...(body !== undefined ? { method: 'POST', body: JSON.stringify(body) } : {}),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new APIError(response.status, typeof data?.detail === 'string' ? data.detail : `Request failed (${response.status})`);
  return data;
}

function Status({ value }: { value: string }) {
  const style = ['Healthy', 'RESOLVED', 'CLOSED', 'recorded', 'Enabled'].includes(value) ? 'good'
    : ['Unhealthy', 'CRITICAL', 'OPEN'].includes(value) ? 'bad' : 'neutral';
  return <span className={'badge ' + style}>{value.replaceAll('_', ' ')}</span>;
}

function Latency({ data }: { data: Check[] }) {
  const rows = data.slice(0, 24).reverse();
  const max = Math.max(1, ...rows.map(row => row.latency_ms));
  return <section className="panel chart">
    <h2>Response time</h2>
    {!rows.length ? <p className="empty">Recorded HTTP checks will appear here.</p> : <>
      <div className="bar-area" aria-label="Recent HTTP check latency">
        {rows.map(row => <div key={row.id} className={'bar ' + (row.healthy ? '' : 'failed')}
          style={{ height: `${Math.max(4, row.latency_ms / max * 100)}%` }}
          title={`${stamp(row.checked_at)} · ${Math.round(row.latency_ms)} ms`} />)}
      </div>
      <p className="subtle">Last {rows.length} checks · peak {Math.round(max)} ms</p>
    </>}
  </section>;
}

function SignIn({ signedIn }: { signedIn: (value: string) => void }) {
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    setPending(true);
    setError('');
    try {
      const result = await api<{ access_token: string }>('/auth/login', '', {
        username: String(fields.get('username')).trim(), password: fields.get('password'),
      });
      signedIn(result.access_token);
    } catch (err) { setError(String(err instanceof Error ? err.message : err)); }
    finally { setPending(false); }
  }

  return <main className="login-page">
    <section className="login panel">
      <div className="brand"><span className="brand-icon" aria-hidden="true">◈</span> CloudSentinel</div>
      <h1>Operations sign-in</h1>
      <p className="subtle">Monitor infrastructure and investigate incidents.</p>
      <form onSubmit={signIn}>
        <label>Username<input name="username" autoComplete="username" required placeholder="local-admin" /></label>
        <label>Password<input type="password" name="password" autoComplete="current-password" required /></label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={pending}>{pending ? 'Signing in…' : 'Sign in'}</button>
      </form>
      <a href="/docs">API documentation ↗</a>
    </section>
  </main>;
}

function App() {
  const [token, setToken] = useState('');
  const [account, setAccount] = useState<Account>();
  const [page, setPage] = useState('Overview');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const [overview, setOverview] = useState<Overview>();
  const [resources, setResources] = useState<Resource[]>([]);
  const [checks, setChecks] = useState<Check[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [report, setReport] = useState<Report>();
  const [incidentReport, setIncidentReport] = useState<Record<string, number>>({});
  const [resource, setResource] = useState<Resource>();
  const [detail, setDetail] = useState<Detail>();
  const [metrics, setMetrics] = useState<Record<string, number>>({});
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [anomalies, setAnomalies] = useState<Anomaly[]>([]);
  const [modelStatus, setModelStatus] = useState('disabled');
  const [findings, setFindings] = useState<Finding[]>([]);
  const [provider, setProvider] = useState('');
  const [busy, setBusy] = useState(false);

  function handleError(value: unknown) {
    if (value instanceof APIError && value.status === 401) setToken('');
    setError(value instanceof Error ? value.message : String(value));
  }

  useEffect(() => {
    if (!token) return;
    let active = true;
    setLoading(true);
    setError('');
    async function load() {
      try {
        const identity = await api<Account>('/auth/me', token);
        const registered = await api<{items: Resource[]}>('/resources?limit=100', token);
        if (!active) return;
        setAccount(identity);
        setResources(registered.items);
        if (page === 'Overview') {
          const [summary, recent, events] = await Promise.all([
            api<Overview>('/dashboard/overview', token), api<Check[]>('/health-checks', token),
            api<Incident[]>('/incidents?limit=6', token),
          ]);
          if (!active) return;
          setOverview(summary); setChecks(recent); setIncidents(events);
        } else if (page === 'Incidents') {
          const data = await api<Incident[]>('/incidents', token);
          if (active) setIncidents(data);
        } else if (page === 'AI analysis') {
          const [data, events, model] = await Promise.all([
            api<Incident[]>('/incidents', token), api<Anomaly[]>('/anomalies', token),
            api<{status: string}>('/models', token),
          ]);
          if (active) { setIncidents(data); setAnomalies(events); setModelStatus(model.status); }
        } else if (page === 'Alerts') {
          const data = await api<Notification[]>('/notifications', token);
          if (active) setNotifications(data);
        } else if (page === 'Reports') {
          const [value, summary] = await Promise.all([
            api<Report>('/reports/availability', token),
            api<{by_severity: Record<string, number>}>('/reports/incidents', token),
          ]);
          if (active) { setReport(value); setIncidentReport(summary.by_severity); }
        } else if (page === 'Demo') {
          const data = await api<Scenario[]>('/demo/scenarios', token);
          if (active) setScenarios(data);
        }
      } catch (err) { if (active) handleError(err); }
      finally { if (active) setLoading(false); }
    }
    void load();
    return () => { active = false; };
  }, [page, token, refresh]);

  useEffect(() => {
    if (!token || page !== 'Overview') return;
    const url = new URL('/api/v1/live', window.location.href);
    url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
    const socket = new WebSocket(url);
    const sendToken = () => socket.send(JSON.stringify({ access_token: token }));
    const receiveOverview = (event: MessageEvent<string>) => setOverview(JSON.parse(event.data) as Overview);
    socket.addEventListener('open', sendToken);
    socket.addEventListener('message', receiveOverview);
    return () => {
      socket.removeEventListener('open', sendToken);
      socket.removeEventListener('message', receiveOverview);
      socket.close();
    };
  }, [token, page]);

  async function act(work: () => Promise<void>) {
    setError(''); setNotice(''); setBusy(true);
    try { await work(); }
    catch (err) { handleError(err); }
    finally { setBusy(false); }
  }

  function navigate(name: string) {
    setDetail(undefined); setResource(undefined); setNotice(''); setFindings([]); setProvider(''); setPage(name);
  }

  function refreshData() { setRefresh(value => value + 1); }

  function openResource(selected: Resource) {
    setResource(selected); setChecks([]); setMetrics({});
    void act(async () => {
      const [history, snapshot] = await Promise.all([
        api<Check[]>(`/health-checks?resource_id=${selected.id}`, token),
        api<{metrics: Record<string, number>} | null>(`/resources/${selected.id}/metrics`, token),
      ]);
      setChecks(history); setMetrics(snapshot?.metrics ?? {});
    });
  }

  function openIncident(id: number) {
    void act(async () => { setDetail(await api<Detail>(`/incidents/${id}`, token)); });
  }

  function register(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const form = event.currentTarget;
    void act(async () => {
      await api('/resources', token, {
        name: fields.get('name'), kind: fields.get('kind'), environment: fields.get('environment'),
        target: String(fields.get('target') || '').trim() || null,
      });
      form.reset(); setNotice('Resource registered.'); refreshData();
    });
  }

  if (!token) return <SignIn signedIn={value => {
    setToken(value); setPage('Overview'); setOverview(undefined); setResource(undefined);
    setDetail(undefined); setChecks([]); setIncidents([]); setAccount(undefined); setNotice('');
  }} />;

  const editor = account?.role === 'operator' || account?.role === 'admin';
  const filter: Record<string, string[]> = {
    Infrastructure: ['linux', 'ec2'], 'API monitoring': ['http', 'api', 'certificate'],
    Databases: ['postgres'], Containers: ['container'],
  };
  const isResourcePage = page in filter || page === 'Metrics';
  const shown = resources.filter(item => !filter[page] || filter[page].includes(item.kind));

  function incidentList(data: Incident[]) {
    return data.length ? <div className="rows">{data.map(item => (
      <button key={item.id} className="data-row" onClick={() => { setPage('Incidents'); openIncident(item.id); }}>
        <span><strong>{item.rule.replaceAll('_', ' ')}</strong><small>{resources.find(row => row.id === item.resource_id)?.name ?? `Resource ${item.resource_id}`} · {stamp(item.first_seen)}</small></span>
        <Status value={item.severity} /> <Status value={item.state} />
      </button>
    ))}</div> : <p className="empty">No incidents in this view.</p>;
  }

  return <div className="layout">
    <aside>
      <div className="brand"><span className="brand-icon" aria-hidden="true">◈</span> CloudSentinel</div>
      <nav aria-label="Console sections">
        {navigation.map(([name, icon]) => <button key={name} aria-current={page === name ? 'page' : undefined} onClick={() => navigate(name)}><span aria-hidden="true">{icon}</span>{name}</button>)}
      </nav>
      <a className="docs-link" href="/docs">API documentation ↗</a>
    </aside>
    <main>
      <header className="topbar">
        <span>Monitoring workspace</span>
        <div>{account?.username && <span className="account">{account.username} · {account.role}</span>}<button onClick={() => setToken('')}>Sign out</button></div>
      </header>
      <section className="content">
        <div className="page-title"><h1>{page}</h1><button onClick={refreshData} disabled={loading}>Refresh</button></div>
        {loading && <p role="status" className="subtle">Loading monitoring data…</p>}
        {error && <p role="alert" className="error">{error}</p>}
        {notice && <p role="status" className="notice">{notice}</p>}

        {page === 'Overview' && <>
          <div className="stats">
            {Object.entries({
              Resources: overview?.resources, 'Healthy HTTP': overview?.http_healthy,
              'Unhealthy HTTP': overview?.http_unhealthy, 'Active incidents': overview?.active_incidents,
            }).map(([label, value]) => <article key={label} className="panel stat"><span>{label}</span><strong>{value ?? '—'}</strong></article>)}
          </div>
          <div className="split"><Latency data={checks} /><section className="panel"><h2>Recent incidents</h2>{incidentList(incidents)}</section></div>
          <section className="panel"><h2>Infrastructure signals</h2><p className="subtle">{overview?.reporting_agents ?? '—'} enrolled agents have reported. Open Metrics to inspect the latest CPU, memory, and disk readings.</p><button onClick={() => navigate('Metrics')}>View metrics</button></section>
        </>}

        {isResourcePage && <>
          <section className="panel"><h2>{page === 'Metrics' ? 'Resources with telemetry or checks' : 'Registered resources'}</h2>
            {shown.length > 0 ? <div className="rows">{shown.map(item => <button key={item.id} className="data-row" onClick={() => openResource(item)}>
              <span><strong>{item.name}</strong><small>{item.kind} · {item.environment}{item.simulated ? ' · Simulated' : ''}</small></span>
              <Status value={item.enabled ? 'Enabled' : 'Disabled'} />
            </button>)}</div> : <p className="empty">No resources in this section.</p>}
          </section>
          {resource && <>
            <section className="panel"><h2>{resource.name}</h2>
              {resource.target && <p className="subtle">{resource.target}</p>}
              {editor && resource.target && resource.enabled && !resource.simulated && <button disabled={busy} onClick={() => void act(async () => {
                await api(`/resources/${resource.id}/checks`, token, {}); setNotice('Check queued. Reopen this resource after the worker finishes.');
              })}>Queue health check</button>}
              {Object.keys(metrics).length ? <div className="gauges">
                {['cpu_percent', 'memory_percent', 'disk_percent'].map(key => <div key={key}><span>{key.replace('_percent','').toUpperCase()}</span><meter min="0" max="100" value={metrics[key] ?? 0} /> <span>{metrics[key] ?? 0}%</span></div>)}
              </div> : <p className="subtle">No agent snapshot has been received for this resource.</p>}
            </section>
            <Latency data={checks} />
            <section className="panel"><h2>Health check history</h2>{checks.length ? <div className="rows">{checks.map(check => <div className="data-row static" key={check.id}>
              <span><strong>{check.status_code ?? check.reason.replaceAll('_',' ')}</strong><small>{stamp(check.checked_at)}</small></span>
              <span>{Math.round(check.latency_ms)} ms</span><Status value={check.healthy ? 'Healthy' : 'Unhealthy'} />
            </div>)}</div> : <p className="empty">No health checks yet.</p>}</section>
          </>}
          {editor && page !== 'Metrics' && <section className="panel"><h2>Register resource</h2><form className="resource-form" onSubmit={register}>
            <label>Name<input name="name" required /></label>
            <label>Type<select name="kind" defaultValue={filter[page][0]} key={page}>{filter[page].map(item => <option key={item}>{item}</option>)}</select></label>
            <label>Environment<select name="environment"><option>development</option><option>staging</option><option>production</option></select></label>
            {page === 'API monitoring' && <label>Approved URL<input name="target" type="url" required /></label>}
            <button className="primary" disabled={busy}>Register</button>
          </form></section>}
        </>}

        {page === 'Incidents' && <>
          <section className="panel"><h2>Incident history</h2>{incidentList(incidents)}</section>
          {detail && <section className="panel"><h2>{detail.incident.rule.replaceAll('_',' ')}</h2>
            <p><Status value={detail.incident.state} /></p>
            <dl>{Object.entries(detail.incident.evidence).map(([key, value]) => <div key={key}><dt>{key.replaceAll('_',' ')}</dt><dd>{String(value)}</dd></div>)}</dl>
            {editor && <div className="actions">{({ OPEN: ['acknowledge','resolve'], ACKNOWLEDGED: ['investigate','resolve'], INVESTIGATING: ['resolve'], RESOLVED: ['close'] } as Record<string,string[]>)[detail.incident.state]?.map(action => (
              <button key={action} disabled={busy} onClick={() => void act(async () => {
                await api(`/incidents/${detail.incident.id}/${action}`, token, {}); openIncident(detail.incident.id); refreshData();
              })}>{action}</button>
            ))}</div>}
            <h3>Timeline</h3>{detail.events.map((item, index) => <p className="timeline" key={index}><strong>{item.action}</strong> <span>{stamp(item.created_at)}</span>{item.detail && <span> · {item.detail}</span>}</p>)}
          </section>}
        </>}

        {page === 'Alerts' && <section className="panel"><h2>Notification history</h2>{notifications.length ? <div className="rows">{notifications.map(item => <div className="data-row static" key={item.id}>
          <span><strong>{item.kind} · {item.channel}</strong><small>Incident {item.incident_id} · {stamp(item.created_at)}</small></span><Status value={item.severity} /><Status value={item.status} />
        </div>)}</div> : <p className="empty">No notifications recorded.</p>}</section>}

        {page === 'Reports' && <section className="panel"><h2>Availability · last 24 hours</h2>
          <p className="metric">{report?.availability_percent != null ? `${report.availability_percent}%` : '—'}</p>
          <p className="subtle">{report?.successful ?? 0} successful checks from {report?.checks ?? 0} observed checks.</p>
          <h3>Incident severity</h3>{Object.keys(incidentReport).length ? Object.entries(incidentReport).map(([key, value]) => <p key={key}>{key} · {value}</p>) : <p className="empty">No incidents recorded.</p>}
        </section>}

        {page === 'AI analysis' && <><section className="panel"><h2>Incident explanation</h2>
          <form onSubmit={event => {
            event.preventDefault();
            const fields = new FormData(event.currentTarget);
            void act(async () => {
              const result = await api<{sections: Finding[]; provider: string}>('/assistant/chat', token, {
                incident_id: Number(fields.get('incident')),
              });
              setFindings(result.sections); setProvider(result.provider);
            });
          }}>
            <label>Incident<select name="incident" required><option value="">Choose an incident</option>{incidents.map(item => <option key={item.id} value={item.id}>{item.rule.replaceAll('_',' ')} · {item.state}</option>)}</select></label>
            <button className="primary" disabled={busy || !incidents.length}>Explain incident</button>
          </form>
          {provider && <p className="subtle">{provider}</p>}
          {findings.map(item => <div key={item.heading}><h3>{item.heading}</h3><ul>{item.items.map(value => <li key={value}>{value}</li>)}</ul></div>)}
        </section><section className="panel"><h2>Experimental anomaly events</h2>
          <p className="subtle">Model {modelStatus} · Synthetic evaluation</p>
          {anomalies.length ? <div className="rows">{anomalies.map(item => <div className="data-row static" key={item.id}>
            <span><strong>{resources.find(resource => resource.id === item.resource_id)?.name ?? `Resource ${item.resource_id}`}</strong><small>{item.model_version} · {stamp(item.observed_at)}</small></span>
            <span>Score {item.score.toFixed(3)} · cutoff {item.threshold.toFixed(3)}</span>
          </div>)}</div> : <p className="empty">No anomaly events recorded.</p>}
        </section></>}

        {page === 'Demo' && <section className="panel"><h2>Simulate an incident</h2><p className="subtle">Scenarios use synthetic data in isolated demo resources.</p>
          {scenarios.map(item => <div key={item.id} className="data-row static"><strong>{item.name}</strong><div className="actions">
            <button disabled={busy || !editor} onClick={() => void act(async () => {
              await api(`/demo/scenarios/${item.id}/start`, token, {}); setNotice('Scenario applied. Open Incidents to investigate.');
            })}>Start</button>
            <button disabled={busy || !editor} onClick={() => void act(async () => {
              await api(`/demo/scenarios/${item.id}/stop`, token, {}); setNotice('Recovery samples recorded.');
            })}>Recover</button>
          </div></div>)}
        </section>}
      </section>
    </main>
  </div>;
}

createRoot(document.getElementById('root')!).render(<App />);
