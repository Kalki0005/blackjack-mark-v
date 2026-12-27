export function ActionBtn({ label, onClick, variant = 'default', disabled = false, icon, ev }) {
  const map = { hit: 'hit', stand: 'stand', double: 'double', split: 'split', deal: 'deal', clear: 'deal', insurance: 'double', decline: 'stand', default: 'stand' }
  return (
    <button onClick={onClick} disabled={disabled}
      className={`action-btn action-btn--${map[variant] || 'stand'} ${disabled ? 'opacity-40 cursor-not-allowed' : ''}`}>
      {icon && <span className="btn-icon">{icon}</span>}<span>{label}</span>
      {typeof ev === 'number' && (
        <span className="text-[10px] font-semibold opacity-90 normal-case tracking-normal" title="Average result of this play, as a share of your bet">
          {ev >= 0 ? '+' : '−'}{Math.abs(ev).toFixed(1)}%
        </span>
      )}
    </button>
  )
}
