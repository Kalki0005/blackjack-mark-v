import { useState } from 'react'
import { apiFetch } from '../lib/api'

export function RenameModal({ username, onRename, onClose }) {
  const [value, setValue] = useState(username || '')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  const submit = async () => {
    const next = value.trim()
    if (!next) { setError('Enter a username.'); return }
    if (next === (username || '')) { onClose(); return }
    setSaving(true); setError('')
    try {
      const res = await apiFetch('/api/account/rename', { method: 'POST', body: { new_username: next } })
      const data = await res.json()
      if (!res.ok) { setError(data.error || 'Could not update username.'); return }
      onRename(data.username)
      onClose()
    } catch { setError('Cannot reach server.') }
    finally { setSaving(false) }
  }

  return (
    <div className="table-modal-backdrop" onClick={onClose}>
      <div className="table-modal" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between mb-4">
          <div>
            <div className="panel-section-title">Profile</div>
            <div className="text-white font-display text-lg mt-1">Change Username</div>
          </div>
          <button onClick={onClose} className="text-white/50 hover:text-white text-xl leading-none">×</button>
        </div>
        <p className="text-[11px] text-white/45 mb-3 leading-relaxed">
          This is how you appear at the table and in rooms. 3–20 characters — letters, numbers, spaces, and <span className="text-white/70">. _ -</span>
          {!username?.includes('@') ? ' It’s also your sign-in name.' : ''}
        </p>
        <input autoFocus type="text" value={value} maxLength={20}
          onChange={e => { setValue(e.target.value); setError('') }}
          onKeyDown={e => e.key === 'Enter' && submit()}
          placeholder="New username"
          className="w-full bg-[#080c12] border border-slate-700 rounded-xl px-4 py-3 text-sm text-white outline-none focus:border-[#c9a227] transition-colors placeholder-slate-600" />
        {error && <p className="text-red-400 text-xs font-mono mt-2">{error}</p>}
        <div className="flex gap-2 mt-4">
          <button onClick={onClose} className="action-btn action-btn--stand flex-1 py-3 text-[10px]">Cancel</button>
          <button onClick={submit} disabled={saving || !value.trim()}
            className={`action-btn action-btn--deal flex-1 py-3 text-[10px] ${saving || !value.trim() ? 'opacity-50 cursor-not-allowed' : ''}`}>
            {saving ? 'Saving…' : 'Save'}
          </button>
        </div>
      </div>
    </div>
  )
}
