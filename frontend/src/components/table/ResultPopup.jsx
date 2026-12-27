/** "You Win" and friends, shown once the dealer's cards have landed. */
export function ResultPopup({ result, delayMs }) {
  return (
    <div className="absolute inset-0 flex items-center justify-center z-30 pointer-events-none">
      <div className="result-popup" style={{ animationDelay: `${delayMs}ms` }}>
        <div className={`result-headline ${result.kind === 'win' ? 'win-overlay' : result.kind === 'loss' ? 'text-red-400' : 'text-slate-300'}`}>
          {result.headline}
        </div>
        {result.kind === 'win' && (
          <div className="result-amount">${result.amount.toLocaleString()}</div>
        )}
        {result.detail && <div className="result-detail">{result.detail}</div>}
        {result.kind === 'push' && result.amount > 0 && (
          <div className="result-amount result-amount--push">${result.amount.toLocaleString()} returned</div>
        )}
        {result.kind === 'loss' && (
          <div className="result-amount result-amount--loss">{result.amount > 0 ? `$${result.amount.toLocaleString()} returned` : 'Better luck next hand'}</div>
        )}
      </div>
    </div>
  )
}
