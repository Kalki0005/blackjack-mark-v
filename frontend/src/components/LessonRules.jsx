/** A lesson's list of rules: [name, the rule, why it matters]. */
export function LessonRules({ title = 'What is different', rules }) {
  return (
    <div className="lh-card">
      <div className="lh-kicker">{title}</div>
      <div className="lh-rulelist">
        {rules.map(([name, rule, why]) => (
          <div key={name} className="lh-ruleitem">
            <div className="lh-ruleitem-head">
              <span className="lh-scene-lbl">{name}</span>
              <span className="text-white font-bold text-[13px] text-right">{rule}</span>
            </div>
            <div className="lh-dim text-[12px] leading-relaxed">{why}</div>
          </div>
        ))}
      </div>
    </div>
  )
}
