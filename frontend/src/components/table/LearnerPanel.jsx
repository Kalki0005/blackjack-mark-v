import { playName } from '../../lib/variants'

/** Learner mode's side panel: the count, the best play and the latest event. */
export function LearnerPanel({ variant, settings, counting, learner, logs }) {
  const showCount = settings.countVisibility !== 'hidden'
  const showHints = settings.showStrategyHints !== false
  return (
    <div className="hud-r">
      {showCount && (
        <div className="hud-r-block">
          <div className="hud-r-title">Hi-Lo Count</div>
          <div className="hud-line"><span className="hud-lbl">Running</span>
            <span className={`hud-val ${counting.runningCount > 0 ? 'text-emerald-300' : counting.runningCount < 0 ? 'text-red-300' : ''}`}>{counting.runningCount}</span></div>
          <div className="hud-line"><span className="hud-lbl">True</span>
            <span className={`hud-val ${counting.trueCount > 1 ? 'text-emerald-300' : counting.trueCount < -1 ? 'text-red-300' : ''}`}>{counting.trueCount}</span></div>
          <div className="hud-line"><span className="hud-lbl">Cards left</span><span className="hud-val">{counting.remainingCards}</span></div>
        </div>
      )}
      {showHints && learner && (
        <div className="hud-r-block">
          <div className="hud-r-title">Optimal Play</div>
          <div className="hud-r-suggestion">{playName(variant.id, learner.suggestion)}</div>
          <div className="hud-r-reason">{learner.reasoning}</div>
          {settings.showBustProb !== false && learner.bustIfHit != null && (
            <div className="hud-line"><span className="hud-lbl">Bust if you {playName(variant.id, 'hit').toLowerCase()}</span><span className="hud-val text-red-300">{learner.bustIfHit}%</span></div>
          )}
          {settings.showWinProb !== false && learner.winIfStand && (
            <div className="hud-line"><span className="hud-lbl">Win if you {playName(variant.id, 'stand').toLowerCase()}</span><span className="hud-val text-emerald-300">{learner.winIfStand.win}%</span></div>
          )}
          {learner.optimalPlay && (
            <div className="hud-line"><span className="hud-lbl">Optimal W/L/P</span>
              <span className="hud-val">{learner.optimalPlay.win}/{learner.optimalPlay.lose}/{learner.optimalPlay.push}%</span></div>
          )}
        </div>
      )}
      {logs.length > 0 && (
        <div className="hud-r-block hud-r-log">{logs[logs.length - 1]}</div>
      )}
    </div>
  )
}
