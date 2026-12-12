import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { MemoryRouter } from 'react-router-dom'
import { App } from './App'
import type { AuditEvent } from './api'

const profile = { id: 'user', handle: 'alice', role: 'member', key_version: 1, used_bytes: 0, quota: 104857600 }
const json = (body: unknown, status = 200) => Response.json(body, { status })

afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals() })

function mount(path: string) {
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
}

describe('QuantumShield views', () => {
  it('signs in with the API and displays real overview metrics', async () => {
    const fetcher = vi.fn(async (url: string) => {
      if (url === '/api/login') return json(profile)
      if (url === '/api/overview') return json({ ...profile, files: 9, active_shares: 4 })
      if (url === '/api/audit') return json([])
      return json({ detail: 'Sign in to continue.' }, 401)
    })
    vi.stubGlobal('fetch', fetcher)
    mount('/login')
    fireEvent.change(screen.getByLabelText('Handle'), { target: { value: 'alice' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'a secure test phrase' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Vault files')).toBeTruthy()
    expect(screen.getByText('9')).toBeTruthy()
    expect(screen.getByText('No matching security events.')).toBeTruthy()
    const [, request] = fetcher.mock.calls.find(([url]) => url === '/api/login') as unknown as [string, RequestInit]
    expect(new Headers(request.headers).get('X-QS-Request')).toBe('1')
    expect(JSON.parse(String(request.body)).handle).toBe('alice')
  })

  it('sends a real file body through the upload API and reports success', async () => {
    const fetcher = vi.fn(async (url: string, _request: RequestInit) => url === '/api/me' ? json(profile) : json({ id: 'file' }, 201))
    vi.stubGlobal('fetch', fetcher)
    mount('/app/upload')
    const input = await screen.findByLabelText('Choose a file')
    const file = new File(['contents'], 'notes.txt', { type: 'text/plain' })
    fireEvent.change(input, { target: { files: [file] } })
    fireEvent.submit(screen.getByRole('button', { name: 'Encrypt and upload' }).closest('form')!)
    expect(await screen.findByText('File encrypted and saved to your vault.')).toBeTruthy()
    const request = fetcher.mock.calls.find(([url]) => url === '/api/files?name=notes.txt')?.[1]
    expect(request?.body).toBe(file)
  })

  it('preserves server validation errors on screen', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => url === '/api/login' ?
      json({ detail: 'Invalid handle or password.' }, 401) : json({}, 401)))
    mount('/login')
    fireEvent.change(screen.getByLabelText('Handle'), { target: { value: 'alice' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'an incorrect password' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    await waitFor(() => expect(screen.getByRole('alert').textContent).toBe('Invalid handle or password.'))
  })

  it('refreshes recorded audit events and retains the last good page during an outage', async () => {
    vi.useFakeTimers()
    const upload = { id: 42, at: 1797060000, event: 'file_uploaded', actor: 'user', actor_handle: 'alice',
      subject: null, subject_handle: null, resource: 'file-id' }
    let events: AuditEvent[] = [upload]
    let unavailable = false
    const fetcher = vi.fn(async (url: string) => {
      if (url === '/api/me') return json(profile)
      if (unavailable) return json({ detail: 'API unavailable.' }, 503)
      return json(events)
    })
    vi.stubGlobal('fetch', fetcher)
    mount('/app/audit')
    await act(async () => { await vi.advanceTimersByTimeAsync(0) })
    expect(within(screen.getByRole('table')).getByText('File uploaded')).toBeTruthy()
    events = [{ ...upload, id: 43, event: 'share_created', subject_handle: 'bob' }, upload]
    await act(async () => { await vi.advanceTimersByTimeAsync(3_000) })
    expect(within(screen.getByRole('table')).getByText('Share created')).toBeTruthy()
    expect(screen.getByText('bob')).toBeTruthy()
    unavailable = true
    await act(async () => { await vi.advanceTimersByTimeAsync(3_000) })
    expect(screen.getByText('Update delayed')).toBeTruthy()
    expect(within(screen.getByRole('table')).getByText('Share created')).toBeTruthy()
    unavailable = false
    events = []
    fireEvent.change(screen.getByLabelText('Event type'), { target: { value: 'login' } })
    await act(async () => { await vi.advanceTimersByTimeAsync(0) })
    expect(fetcher.mock.calls.some(([url]) => url === '/api/audit?event_type=login')).toBe(true)
    expect(screen.getByText('No matching security events.')).toBeTruthy()
  })
})
