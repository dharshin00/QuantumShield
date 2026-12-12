import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Activity, ArrowDownToLine, ArrowRight, BadgeCheck, ChevronRight, Database, FileLock2, Files, FlaskConical,
  Gauge, KeyRound, LogOut, Menu, QrCode, RefreshCw, Search, Settings, Share2, Shield, ShieldAlert, ShieldCheck,
  Trash2, UploadCloud, Users, X } from 'lucide-react'
import { Link, NavLink, Navigate, Route, Routes, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { api, ApiError, download, post } from './api'
import type { AuditEvent, Benchmark, KeyCard, Overview, Profile, Share, VaultFile } from './api'
import { useData } from './live-data'

const errorMessage = (err: unknown) => err instanceof Error ? err.message : 'Something went wrong.'
const date = (seconds: number) => new Date(seconds * 1000).toLocaleString()
const pretty = (text: string) => text.replaceAll('_', ' ')
const bytes = (value: number) => value < 1024 ? value + ' B' :
  value < 1024 * 1024 ? (value / 1024).toFixed(1) + ' KiB' : (value / (1024 * 1024)).toFixed(1) + ' MiB'

function Feedback({ error, success }: { error?: string; success?: string }) {
  return <>{error && <p className="feedback error" role="alert">{error}</p>}
    {success && <p className="feedback success" role="status">{success}</p>}</>
}

function Load<T>({ source, children }: { source: { data: T | null; error: string; refresh: () => void }; children: (data: T) => ReactNode }) {
  if (source.error && source.data === null) return <><Feedback error={source.error} /><button onClick={source.refresh}>Retry</button></>
  if (source.data === null) return <p className="panel muted" role="status">Loading…</p>
  return <>{source.error && <p className="notice" role="alert">Showing the last successful update. {source.error}</p>}
    {children(source.data)}</>
}

function LiveStatus({ source }: { source: { error: string; updatedAt: number | null; refresh: () => void } }) {
  const time = source.updatedAt === null ? null : new Date(source.updatedAt)
  return <div className="live-status">
    <span className={source.error ? 'live-indicator offline' : time ? 'live-indicator online' : 'live-indicator'} />
    <span>{source.error ? 'Update delayed' : time ? 'Auto-refresh' : 'Connecting'}</span>
    {time && <time dateTime={time.toISOString()} title={'Last synced ' + time.toLocaleString()}>
      {time.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
    </time>}
    <button type="button" className="icon refresh" onClick={source.refresh} title="Refresh now" aria-label="Refresh now"><RefreshCw size={15} /></button>
  </div>
}

function useAction() {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  async function run(task: () => Promise<unknown>, message = '') {
    setError('')
    setSuccess('')
    setPending(true)
    try { await task(); setSuccess(message) }
    catch (err) { setError(errorMessage(err)) }
    finally { setPending(false) }
  }
  return { run, pending, error, success }
}

function Brand({ workspace = false }: { workspace?: boolean }) {
  return <Link to={workspace ? '/app' : '/'} className="brand"><span><ShieldCheck size={21} /></span>QuantumShield</Link>
}

function Page({ title, description, action, children }: {
  title: string; description?: string; action?: ReactNode; children: ReactNode
}) {
  return <><header className="page-heading"><div><h1>{title}</h1>{description && <p>{description}</p>}</div>{action}</header>{children}</>
}

function Landing() {
  return <div className="landing"><header className="public-nav"><Brand /><Link className="button" to="/login">Sign in</Link></header>
    <main className="hero"><div>
      <p className="eyebrow"><Shield size={16} /> POST-QUANTUM FILE SHARING</p>
      <h1>Protect files for the <em>long term.</em></h1>
      <p>Store encrypted files, verify recipient fingerprints, and manage time-limited access from one workspace.</p>
      <Link className="button primary" to="/register">Create account <ArrowRight size={18} /></Link>
    </div><div className="hero-card panel">
      <FileLock2 size={44} />
      <h2>Inside the vault</h2>
      <ul className="feature-list">
        <li><KeyRound /> Recipient-specific keys <small>ML-KEM-768</small></li>
        <li><BadgeCheck /> Signed file integrity <small>ML-DSA-44</small></li>
        <li><Database /> Authenticated encryption <small>AES-256-GCM</small></li>
      </ul>
    </div></main>
    <footer>QuantumShield · Server-managed cryptography</footer>
  </div>
}

function Auth({ register, onLogin }: { register: boolean; onLogin: (profile: Profile) => void }) {
  const action = useAction()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    void action.run(async () => {
      if (register) {
        await post('/register', values)
        navigate('/login?registered=1')
      } else {
        onLogin(await post<Profile>('/login', values))
        navigate('/app')
      }
    })
  }
  return <div className="landing"><header className="public-nav"><Brand /></header><main className="auth panel">
    <h1>{register ? 'Create your account' : 'Sign in'}</h1>
    <Feedback error={action.error} success={params.has('registered') ? 'Account created. Sign in to open your vault.' :
      params.get('password') === 'changed' ? 'Password changed. Sign in with your new password.' : ''} />
    <form onSubmit={submit} className="form">
      <label>Handle<input name="handle" required pattern="[a-z0-9][a-z0-9_\-]{2,31}" autoComplete="username" /></label>
      {register && <small>Use 3–32 lowercase letters, digits, underscores or hyphens.</small>}
      <label>Password<input name="password" type="password" minLength={12} maxLength={128} required autoComplete={register ? 'new-password' : 'current-password'} /></label>
      <button className="primary" disabled={action.pending}>{action.pending ? 'Working…' : register ? 'Create account' : 'Sign in'}</button>
    </form>
    <p className="muted">{register ? 'Already registered?' : 'New to QuantumShield?'} {' '}
      <Link to={register ? '/login' : '/register'}>{register ? 'Sign in' : 'Create an account'}</Link></p>
  </main></div>
}

const navigation = [
  { title: 'Workspace', links: [['', 'Overview', Gauge], ['vault', 'File vault', Files],
    ['upload', 'Upload file', UploadCloud], ['shares', 'Shared files', Share2]] },
  { title: 'Security', links: [['audit', 'Audit log', Activity], ['keys', 'Key management', KeyRound],
    ['exchange', 'QR exchange', QrCode], ['lab', 'Cryptography lab', FlaskConical]] },
] as const

function Workspace({ profile, onLogout }: { profile: Profile; onLogout: () => void }) {
  const [open, setOpen] = useState(false)
  const route = useLocation()
  const action = useAction()
  useEffect(() => { setOpen(false) }, [route.pathname])
  const segment = route.pathname.split('/')[2] ?? ''
  const currentPage = navigation.flatMap(group => [...group.links]).find(([path]) => path === segment)?.[1]
    ?? (segment === 'admin' ? 'Administration' : 'Settings')
  return <div className="workspace">
    <a className="skip-link" href="#main">Skip to content</a>
    <aside id="navigation" className={open ? 'sidebar panel-open' : 'sidebar'}>
      <Brand workspace />
      <nav aria-label="Workspace">{navigation.map(group => <div className="nav-group" key={group.title}>
        <p>{group.title}</p>
        {group.links.map(([path, label, Icon]) =>
          <NavLink key={label} to={'/app' + (path ? '/' + path : '')} end><Icon size={17} />{label}</NavLink>)}
      </div>)}
        <div className="nav-group"><p>Account</p><NavLink to="/app/settings"><Settings size={17} />Settings</NavLink>
          {profile.role === 'admin' && <NavLink to="/app/admin"><Users size={17} />Administration</NavLink>}
        </div>
      </nav>
      <button className="logout" disabled={action.pending} onClick={() => action.run(async () => { await post('/logout'); onLogout() })}>
        <LogOut size={17} /> Sign out
      </button>
    </aside>
    <div className="workspace-content">
      <div className="topbar"><div className="topbar-path">
        <button className="menu" aria-label={open ? 'Close navigation' : 'Open navigation'}
          aria-expanded={open} aria-controls="navigation" onClick={() => setOpen(!open)}>{open ? <X /> : <Menu />}</button>
        <Link to="/app" className="breadcrumb">Workspace</Link><ChevronRight className="breadcrumb" size={14} />
        <span aria-current="page">{currentPage}</span>
      </div>
        <Link to="/app/settings" className="identity">
          <span className="avatar">{profile.handle.slice(0, 2).toUpperCase()}</span>
          <span className="identity-text"><strong>{profile.handle}</strong><small>{profile.role === 'admin' ? 'Administrator' : 'Member'}</small></span>
        </Link>
      </div>
      <main id="main" className="main"><Feedback error={action.error} /><Routes>
        <Route index element={<OverviewPage />} />
        <Route path="vault" element={<Vault />} />
        <Route path="upload" element={<Upload />} />
        <Route path="shares" element={<Shares />} />
        <Route path="keys" element={<Keys />} />
        <Route path="exchange" element={<Exchange />} />
        <Route path="lab" element={<Lab />} />
        <Route path="audit" element={<Audit />} />
        <Route path="settings" element={<UserSettings onPasswordChange={onLogout} />} />
        {profile.role === 'admin' && <Route path="admin" element={<Admin />} />}
        <Route path="*" element={<Navigate to="/app" replace />} />
      </Routes></main>
    </div>
  </div>
}

export function App() {
  const [profile, setProfile] = useState<Profile | null | undefined>(undefined)
  const [failure, setFailure] = useState('')
  const pendingCheck = useRef<AbortController | null>(null)
  const signedIn = useCallback((data: Profile) => {
    pendingCheck.current?.abort()
    setProfile(data)
  }, [])
  const refresh = useCallback(() => {
    pendingCheck.current?.abort()
    const check = new AbortController()
    pendingCheck.current = check
    setFailure('')
    api<Profile>('/me', { signal: check.signal }).then(data => {
      if (!check.signal.aborted) setProfile(data)
    }).catch(err => {
      if (check.signal.aborted) return
      if (err instanceof ApiError && err.status === 401) setProfile(null)
      else setFailure(errorMessage(err))
    })
  }, [])
  useEffect(() => {
    refresh()
    const expired = () => setProfile(null)
    window.addEventListener('qs-session-expired', expired)
    return () => {
      pendingCheck.current?.abort()
      window.removeEventListener('qs-session-expired', expired)
    }
  }, [refresh])
  return <Routes>
    <Route path="/" element={<Landing />} />
    <Route path="/login" element={profile ? <Navigate to="/app" replace /> : <Auth key="login" register={false} onLogin={signedIn} />} />
    <Route path="/register" element={profile ? <Navigate to="/app" replace /> : <Auth key="register" register onLogin={signedIn} />} />
    <Route path="/app/*" element={profile ? <Workspace profile={profile} onLogout={() => setProfile(null)} /> :
      failure ? <main className="auth panel"><Feedback error={failure} /><button onClick={refresh}>Retry</button></main> :
      profile === undefined ? <main className="auth panel" role="status">Checking your session…</main> : <Navigate to="/login" replace />} />
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes>
}

function Stats({ entries }: { entries: [string, ReactNode, ReactNode][] }) {
  return <div className="stats">{entries.map(([label, value, icon]) => <article className="panel stat" key={label}>
    <div><span className="metric-icon">{icon}</span><span>{label}</span></div><strong>{value}</strong>
  </article>)}</div>
}

function OverviewPage() {
  const overview = useData<Overview>('/overview', true)
  const audit = useData<AuditEvent[]>('/audit', true)
  return <Page title="Overview" description="Your encrypted vault, shared access, and recent security activity."
    action={<Link className="button primary" to="/app/upload"><UploadCloud size={18} /> Upload file</Link>}>
    <Load source={overview}>{data => <Stats entries={[
      ['Vault files', data.files, <Files size={17} />], ['Active shares', data.active_shares, <Share2 size={17} />],
      ['Storage used', bytes(data.used_bytes), <Database size={17} />], ['Current key version', data.key_version, <KeyRound size={17} />],
    ]} />}</Load>
    <div className="overview-grid">
      <section className="panel section activity-panel" aria-labelledby="recent-events">
        <header className="section-heading"><div><h2 id="recent-events">Recent activity</h2>
          <p className="muted">Latest events from the audit log</p></div><LiveStatus source={audit} /></header>
        <Load source={audit}>{events => <ActivityList events={events.slice(0, 7)} />}</Load>
        <div className="panel-footer"><Link to="/app/audit">View audit log <ArrowRight size={15} /></Link></div>
      </section>
      <div className="overview-side">
        <Load source={overview}>{data => <section className="panel section storage">
          <h2>Vault capacity</h2>
          <div><strong>{bytes(data.used_bytes)}</strong><span>of {bytes(data.quota)}</span></div>
          <progress aria-label="Vault storage used" value={data.used_bytes} max={data.quota} />
          <Link to="/app/vault">Open vault <ArrowRight size={15} /></Link>
        </section>}</Load>
        <section className="panel section quick-links"><h2>Access & keys</h2>
          <Link to="/app/shares"><Share2 size={17} /> Shared files <ChevronRight size={16} /></Link>
          <Link to="/app/keys"><KeyRound size={17} /> Key management <ChevronRight size={16} /></Link>
          <Link to="/app/exchange"><QrCode size={17} /> Verify a fingerprint <ChevronRight size={16} /></Link>
        </section>
      </div>
    </div>
  </Page>
}

function Empty({ children }: { children: ReactNode }) {
  return <div className="empty"><FileLock2 size={26} /><p>{children}</p></div>
}

function Vault() {
  const source = useData<VaultFile[]>('/files', true)
  const action = useAction()
  return <Page title="File vault" description="Download, share, or delete files you own."
    action={<Link className="button primary" to="/app/upload"><UploadCloud size={18} /> Upload file</Link>}>
    <Feedback {...action} />
    <section className="panel section"><div className="section-heading"><h2>Vault contents</h2><LiveStatus source={source} /></div>
      <Load source={source}>{files => files.length ? <div className="table-wrap"><table>
      <thead><tr><th>File</th><th>Size</th><th>Uploaded</th><th>Actions</th></tr></thead>
      <tbody>{files.map(file => <tr key={file.id}><td><FileLock2 size={16} /> {file.name}</td><td>{bytes(file.size)}</td><td>{date(file.created)}</td>
        <td><div className="actions">
          <button className="icon" title="Download" aria-label={'Download ' + file.name} disabled={action.pending} onClick={() => action.run(() => download(file.id, file.name))}><ArrowDownToLine size={17} /></button>
          <Link className="button icon" title="Share" aria-label={'Share ' + file.name} to={'/app/shares?file=' + file.id}><Share2 size={17} /></Link>
          <button className="icon danger" title="Delete" aria-label={'Delete ' + file.name} disabled={action.pending} onClick={() => {
            if (window.confirm('Delete ' + file.name + ' and remove all its shares?')) void action.run(async () => {
              await api('/files/' + file.id, { method: 'DELETE' }); source.refresh()
            }, 'File deleted.')
          }}><Trash2 size={17} /></button>
        </div></td></tr>)}</tbody>
    </table></div> : <Empty>Your vault is empty.</Empty>}</Load></section>
  </Page>
}

function Upload() {
  const action = useAction()
  const [file, setFile] = useState<File | null>(null)
  return <Page title="Upload file" description="The server encrypts and signs your file before storage.">
    <section className="panel section narrow">
      <form className="form" onSubmit={event => {
        event.preventDefault()
        if (!file) return
        const form = event.currentTarget
        void action.run(async () => {
          await api('/files?name=' + encodeURIComponent(file.name), {
            method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file,
          })
          form.reset()
          setFile(null)
        }, 'File encrypted and saved to your vault.')
      }}>
        <label className="drop"><UploadCloud size={32} /><span>Choose a file</span><small>TXT, CSV, PDF, PNG or JPEG · Up to 10 MiB</small>
          <input type="file" aria-label="Choose a file" accept=".txt,.csv,.pdf,.png,.jpg,.jpeg" required onChange={event => setFile(event.target.files?.[0] ?? null)} />
        </label>
        {file && <p>{file.name} · {bytes(file.size)}</p>}
        <Feedback {...action} />
        <button className="primary" disabled={!file || action.pending}>{action.pending ? 'Encrypting…' : 'Encrypt and upload'}</button>
      </form>
    </section>
  </Page>
}

function Shares() {
  const [params, setParams] = useSearchParams()
  const source = useData<Share[]>('/shares', true)
  const files = useData<VaultFile[]>('/files', true)
  const action = useAction()
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const fields = new FormData(form)
    void action.run(async () => {
      await post('/files/' + fields.get('file') + '/shares', {
        handle: fields.get('handle'), fingerprint: String(fields.get('fingerprint')).trim(), hours: Number(fields.get('hours')),
      })
      form.reset()
      source.refresh()
    }, 'Share created.')
  }
  return <Page title="Shared files" description="Grant time-limited access using a verified recipient fingerprint.">
    <p className="notice">Revocation ends future access. Recipients may retain plaintext or keys they already obtained.</p>
    <Feedback {...action} />
    <section className="panel section"><h2>Share a file</h2><Load source={files}>{items => items.length ?
      <form className="form share-form" onSubmit={submit}>
        <label>File<select name="file" value={params.get('file') ?? ''} required
          onChange={event => setParams(event.target.value ? { file: event.target.value } : {}, { replace: true })}>
          <option value="">Choose a file</option>{items.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label>
        <label>Recipient handle<input name="handle" required maxLength={32} /></label>
        <label>Verified SHA-256 fingerprint<input name="fingerprint" required minLength={64} maxLength={64} /></label>
        <label>Expires after (hours)<input name="hours" type="number" min={1} max={720} defaultValue={24} required /></label>
        <button className="primary" disabled={action.pending}>Create share</button>
      </form> : <Empty>Upload a file before creating a share.</Empty>}</Load>
    </section>
    <section className="panel section"><div className="section-heading"><h2>Share history</h2><LiveStatus source={source} /></div>
      <Load source={source}>{items => items.length ? <div className="table-wrap"><table>
      <thead><tr><th>File</th><th>Direction</th><th>Expires</th><th>Status</th><th>Action</th></tr></thead>
      <tbody>{items.map(item => <tr key={item.grant_id}><td>{item.name}</td><td>{item.outgoing ? 'To ' + item.recipient : 'Received'}</td>
        <td>{date(item.expires)}</td><td><span className={'status ' + (item.active ? 'active' : '')}>{item.active ? 'Active' : item.revoked ? 'Revoked' : 'Expired'}</span></td>
        <td>{item.active && (item.outgoing ? <button disabled={action.pending} onClick={() => action.run(async () => {
          await api('/shares/' + item.grant_id, { method: 'DELETE' }); source.refresh()
        }, 'Share revoked.')}>Revoke</button> : <button disabled={action.pending} onClick={() => action.run(() => download(item.id, item.name))}>Download</button>)}</td>
      </tr>)}</tbody>
    </table></div> : <Empty>No file shares yet.</Empty>}</Load></section>
  </Page>
}

function Keys() {
  const source = useData<KeyCard[]>('/keys', true)
  const action = useAction()
  return <Page title="Key management" description="Rotate your active keyset while preserving access to existing files.">
    <Feedback {...action} />
    <Load source={source}>{cards => cards.map((card, index) => <article className="panel section" key={card.version}>
      <div className="section-heading"><h2>Version {card.version}</h2><span className={'status ' + (index ? '' : 'active')}>{index ? 'Retained' : 'Active'}</span></div>
      <p className="muted">{card.suite}</p><code className="fingerprint">{card.fingerprint}</code>
    </article>)}</Load>
    <button className="primary" disabled={action.pending} onClick={() => action.run(async () => {
      await post('/keys/rotate'); source.refresh()
    }, 'New keyset activated.')}>Rotate keyset</button>
  </Page>
}

function Exchange() {
  const own = useData<KeyCard[]>('/keys', true)
  const action = useAction()
  const [match, setMatch] = useState<KeyCard | null>(null)
  return <Page title="QR key exchange" description="Compare fingerprints through a trusted channel before sharing.">
    <div className="pair"><section className="panel section"><h2>Your public key card</h2><Load source={own}>{cards => cards[0] && <>
      <img className="qr" src={'/api/keys/qr?v=' + cards[0].version} alt={'Public key fingerprint QR for ' + cards[0].handle} />
      <p>{cards[0].handle} · Version {cards[0].version}</p>
      <code className="fingerprint">{cards[0].fingerprint}</code>
    </>}</Load></section>
    <section className="panel section"><h2>Verify a recipient</h2>
      <form className="form" onSubmit={event => {
        event.preventDefault()
        const fields = new FormData(event.currentTarget)
        setMatch(null)
        void action.run(async () => {
          const card = await api<KeyCard>('/directory/' + encodeURIComponent(String(fields.get('handle')).trim()))
          const input = String(fields.get('fingerprint')).trim()
          const fromQr = 'quantumshield:v1:' + card.handle + ':' + card.version + ':' + card.fingerprint
          if (input !== fromQr && input !== card.fingerprint) throw new Error('Fingerprint does not match the current public key card.')
          setMatch(card)
        })
      }}>
        <label>Recipient handle<input name="handle" required maxLength={32} /></label>
        <label>Fingerprint or scanned QR text<textarea name="fingerprint" required maxLength={140} rows={3} /></label>
        <button className="primary" disabled={action.pending}>Verify fingerprint</button>
      </form>
      <Feedback error={action.error} success={match ? 'Fingerprint matched ' + match.handle + ', version ' + match.version + '.' : ''} />
      {match && <code className="fingerprint">{match.fingerprint}</code>}
    </section></div>
  </Page>
}

function Lab() {
  const action = useAction()
  const [result, setResult] = useState<Benchmark | null>(null)
  return <Page title="Cryptography laboratory" description="Run cryptographic operations on the server and compare timings within each purpose.">
    <section className="panel section"><form className="form inline" onSubmit={event => {
      event.preventDefault()
      const count = new FormData(event.currentTarget).get('runs')
      setResult(null)
      void action.run(async () => setResult(await post<Benchmark>('/lab?runs=' + count)))
    }}><label>Iterations<input name="runs" type="number" min={3} max={50} required defaultValue={10} /></label>
      <button className="primary" disabled={action.pending}><FlaskConical size={17} />{action.pending ? 'Running…' : 'Run benchmark'}</button></form>
      <Feedback error={action.error} />
    </section>
    {result && <><p className="notice" role="status">{result.runs} runs per operation · {bytes(result.message_bytes)} message · Tamper check {result.tamper_rejected ? 'passed' : 'failed'}</p>
      {([
        ['Key establishment', ['ML-KEM-768', 'X25519']],
        ['Digital signatures', ['ML-DSA-44', 'Ed25519']],
        ['Bulk encryption', ['AES-256-GCM', 'ChaCha20-Poly1305']],
      ] as const).map(([title, algorithms]) => <section className="panel section" key={title}>
        <h2>{title}</h2>
        {algorithms.map(name => result.sizes[name] && <p className="muted" key={name}>{name} · {Object.entries(result.sizes[name]).map(([field, size]) => pretty(field) + ' ' + size.toLocaleString() + ' B').join(' · ')}</p>)}
        <div className="table-wrap"><table><thead><tr><th>Algorithm</th><th>Operation</th><th>Min μs</th><th>Median μs</th><th>Max μs</th></tr></thead>
          <tbody>{result.measurements.filter(row => algorithms.some(name => name === row.algorithm)).map(row => <tr key={row.algorithm + row.operation}>
            <td>{row.algorithm}</td><td>{row.operation}</td><td>{row.min_us}</td><td>{row.median_us}</td><td>{row.max_us}</td></tr>)}</tbody>
        </table></div>
      </section>)}</>}
  </Page>
}

const eventDetails = {
  registration: ['Account registered', Users, 'identity'],
  login: ['Signed in', KeyRound, 'identity'],
  login_failed: ['Sign-in failed', ShieldAlert, 'warning'],
  logout: ['Signed out', LogOut, 'identity'],
  password_change_failed: ['Password change failed', ShieldAlert, 'warning'],
  password_changed: ['Password changed', KeyRound, 'identity'],
  admin_promoted: ['Administrator access granted', Users, 'identity'],
  keys_rotated: ['Keyset rotated', KeyRound, 'identity'],
  file_uploaded: ['File uploaded', UploadCloud, 'file'],
  file_downloaded: ['File downloaded', ArrowDownToLine, 'file'],
  file_deleted: ['File deleted', Trash2, 'file'],
  share_created: ['Share created', Share2, 'sharing'],
  share_revoked: ['Share revoked', Shield, 'sharing'],
  access_denied: ['Access denied', ShieldAlert, 'warning'],
  integrity_failure: ['Integrity check failed', ShieldAlert, 'warning'],
} as const

function describeEvent(name: string) {
  return eventDetails[name as keyof typeof eventDetails] ?? [pretty(name), Activity, 'identity'] as const
}

function eventActor(event: AuditEvent) {
  if (event.actor_handle) return event.actor_handle
  if (event.event === 'admin_promoted') return 'Local operator'
  if (event.event === 'login_failed') return 'Unidentified account'
  return event.actor ?? 'Unknown'
}

function EventTime({ seconds }: { seconds: number }) {
  return <time dateTime={new Date(seconds * 1000).toISOString()}>{date(seconds)}</time>
}

function ActivityList({ events }: { events: AuditEvent[] }) {
  if (!events.length) return <Empty>No matching security events.</Empty>
  return <ul className="event-list">{events.map(event => {
    const [label, Icon, type] = describeEvent(event.event)
    return <li key={event.id}>
      <span className={'event-icon ' + type}><Icon size={17} /></span>
      <div><strong>{label}</strong><p>{eventActor(event)}{event.subject_handle ? ' → ' + event.subject_handle : ''}</p></div>
      <EventTime seconds={event.at} />
    </li>
  })}</ul>
}

function AuditRows({ events }: { events: AuditEvent[] }) {
  return events.length ? <div className="table-wrap"><table className="audit-table" role="table" aria-label="Recorded security events">
    <thead><tr><th scope="col">Event</th><th scope="col">Actor</th><th scope="col">Account affected</th>
      <th scope="col">Recorded at</th><th scope="col">Resource ID</th></tr></thead>
    <tbody role="rowgroup">{events.map(event => {
      const [label, Icon, type] = describeEvent(event.event)
      return <tr key={event.id} role="row"><td role="cell"><div className="audit-event"><span className={'event-icon ' + type}><Icon size={16} /></span>
        <div><strong>{label}</strong><small>#{event.id}</small></div></div></td>
        <td role="cell"><span className="audit-field" aria-hidden="true">Actor</span>{eventActor(event)}</td>
        <td role="cell"><span className="audit-field" aria-hidden="true">Account affected</span>{event.subject_handle ?? '—'}</td>
        <td role="cell"><span className="audit-field" aria-hidden="true">Recorded at</span><EventTime seconds={event.at} /></td>
        <td role="cell"><span className="audit-field" aria-hidden="true">Resource ID</span><code>{event.resource ?? '—'}</code></td></tr>
    })}</tbody></table></div> : <Empty>No matching security events.</Empty>
}

function Audit() {
  const [query, setQuery] = useState('')
  const [before, setBefore] = useState<number | null>(null)
  const source = useData<AuditEvent[]>('/audit?event_type=' + encodeURIComponent(query) + (before ? '&before=' + before : ''), before === null)
  return <Page title="Security audit log" description="Review recorded authentication, file access, sharing, and integrity events.">
    <section className="panel section audit-panel"><header className="section-heading audit-tools">
      <label className="audit-filter"><Search size={17} /><span>Event type</span>
        <select value={query} onChange={event => { setBefore(null); setQuery(event.target.value) }}>
          <option value="">All events</option>
          {Object.entries(eventDetails).map(([name, [label]]) => <option key={name} value={name}>{label}</option>)}
        </select>
      </label>
      {before === null ? <LiveStatus source={source} /> : <span className="muted">Historical results</span>}
    </header>
      <Load source={source}>{events => <><AuditRows events={events} /><div className="audit-pagination">
        <span className="muted">{events.length} {events.length === 1 ? 'event' : 'events'} shown</span><div className="actions">
        {before && <button onClick={() => setBefore(null)}>Newest events</button>}
        {events.length === 100 && <button onClick={() => setBefore(events[99].id)}>Older events</button>}
      </div></div></>}</Load>
    </section>
  </Page>
}

function UserSettings({ onPasswordChange }: { onPasswordChange: () => void }) {
  const profile = useData<Profile>('/me')
  const action = useAction()
  const navigate = useNavigate()
  return <Page title="Account settings"><Load source={profile}>{data => <section className="panel section narrow">
    <h2>Profile</h2><dl><dt>Handle</dt><dd>{data.handle}</dd><dt>Account role</dt><dd>{data.role}</dd>
      <dt>Storage quota</dt><dd>{bytes(data.quota)}</dd><dt>Session lifetime</dt><dd>8 hours from sign-in</dd></dl>
    <Link to="/app/keys">Manage encryption keys <ArrowRight size={16} /></Link>
  </section>}</Load>
    <section className="panel section narrow"><h2>Change password</h2>
      <p className="muted">Changing your password signs you out on all devices.</p>
      <form className="form" onSubmit={event => {
        event.preventDefault()
        const values = Object.fromEntries(new FormData(event.currentTarget))
        void action.run(async () => {
          await post('/me/password', values)
          onPasswordChange()
          navigate('/login?password=changed')
        })
      }}>
        <label>Current password<input name="current_password" type="password" required minLength={12} maxLength={128} autoComplete="current-password" /></label>
        <label>New password<input name="new_password" type="password" required minLength={12} maxLength={128} autoComplete="new-password" /></label>
        <Feedback error={action.error} />
        <button disabled={action.pending} className="primary">Change password</button>
      </form>
    </section>
  </Page>
}

function Admin() {
  const source = useData<{ accounts: number; files: number; events: Record<string, number> }>('/admin', true)
  return <Page title="Administration" description="Review account totals and security activity across the workspace."
    action={<LiveStatus source={source} />}>
    <Load source={source}>{data => <><Stats entries={[
      ['Accounts', data.accounts, <Users size={18} />], ['Vault files', data.files, <Files size={18} />],
      ['Access denials', data.events.access_denied ?? 0, <Shield size={18} />],
      ['Integrity failures', data.events.integrity_failure ?? 0, <Activity size={18} />],
    ]} /><section className="panel section"><div className="section-heading"><h2>Recorded events by type</h2>
      <Link to="/app/audit">View audit log <ArrowRight size={16} /></Link></div>
      {Object.keys(data.events).length ? <div className="table-wrap"><table>
        <thead><tr><th>Event type</th><th>Count</th></tr></thead>
        <tbody>{Object.entries(data.events).sort((a, b) => b[1] - a[1]).map(([name, count]) =>
          <tr key={name}><td>{describeEvent(name)[0]}</td><td>{count}</td></tr>)}</tbody>
      </table></div> : <Empty>No matching security events.</Empty>}</section></>}</Load>
  </Page>
}
