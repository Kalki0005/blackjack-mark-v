import { ActionBtn } from '../casino/ActionBtn'
import { playName } from '../../lib/variants'
import { switchTotals } from '../../lib/tableView'
import { TurnClock } from './TurnClock'

/** The plays, over the dealer area so they never cover a hand. */
export function DecisionDock({ variant, tableState, hands, activeHand, playEv, onAction }) {
  const rescuing = !!activeHand?.canRescue
  const totals = activeHand?.canSwitch ? switchTotals(hands) : null
  const label = (play) => `${activeHand?.freePlays?.includes(play) ? 'Free ' : ''}${playName(variant.id, play)}`
  return (
    <div className="decision-dock">
      <div className="decision-dock-label">{totals ? 'Swap the second cards?' : rescuing ? 'Keep the double, or rescue it?' : 'Make Your Decision'}</div>
      <div className="decision-timer">
        <span className="text-xl font-display font-bold text-white z-10"><TurnClock tableState={tableState} /></span>
      </div>
      {totals ? (
        <div className="center-actions">
          <ActionBtn label={`Switch: ${totals.switch}`} variant="double" icon="⇄" ev={playEv?.switch} onClick={() => onAction('switch')} />
          <ActionBtn label={`Keep: ${totals.keep}`} variant="hit" icon="✓" ev={playEv?.keep} onClick={() => onAction('keep')} />
        </div>
      ) : (<div className="center-actions">
        {rescuing ? (
          <ActionBtn label="Rescue" variant="double" icon="↩" ev={playEv?.rescue} onClick={() => onAction('rescue')} />
        ) : (<>
          <ActionBtn label={label('double')} variant="double" icon="2×" disabled={!activeHand?.canDouble} ev={playEv?.double} onClick={() => onAction('double')} />
          <ActionBtn label={playName(variant.id, 'hit')} variant="hit" icon="+" disabled={activeHand?.canHit === false} ev={playEv?.hit} onClick={() => onAction('hit')} />
        </>)}
        <ActionBtn label={playName(variant.id, 'stand')} variant="stand" icon="−" disabled={activeHand?.canStand === false} ev={playEv?.stand} onClick={() => onAction('stand')} />
        {!rescuing && <ActionBtn label={label('split')} variant="split" icon="⑂" disabled={!activeHand?.canSplit} ev={playEv?.split} onClick={() => onAction('split')} />}
        {activeHand?.canSurrender && <ActionBtn label="Surrender" variant="decline" icon="⚑" ev={playEv?.surrender} onClick={() => onAction('surrender')} />}
      </div>)}
    </div>
  )
}
