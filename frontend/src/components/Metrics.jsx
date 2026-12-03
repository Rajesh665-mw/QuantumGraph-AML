import { fmt3 } from '../utils/format'

export function MetricsTable({ models, highlight }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead>
          <tr>
            {['Model', 'Precision', 'Recall', 'F1', 'PR-AUC', 'ROC-AUC', 'Accuracy', 'FPR', 'Train (s)', 'Predict (s)'].map((h) => (
              <th key={h} className="th">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {models.map((m) => {
            const x = m.metrics
            const best = m.key === highlight
            return (
              <tr key={m.key} className={`border-t border-line ${best ? 'bg-mint/5' : ''}`}>
                <td className="td font-medium">
                  {m.name}
                  {best && <span className="ml-2 rounded bg-mint/15 px-1.5 py-0.5 text-[10px] font-medium text-mint">Best PR-AUC</span>}
                </td>
                <td className="td">{fmt3(x.precision)}</td>
                <td className="td">{fmt3(x.recall)}</td>
                <td className="td">{fmt3(x.f1)}</td>
                <td className="td font-medium">{fmt3(x.pr_auc)}</td>
                <td className="td">{fmt3(x.roc_auc)}</td>
                <td className="td">{fmt3(x.accuracy)}</td>
                <td className="td">{fmt3(x.fpr)}</td>
                <td className="td text-muted">{x.train_seconds ?? '-'}s</td>
                <td className="td text-muted">{x.predict_seconds !== undefined ? `${x.predict_seconds}s` : '-'}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export function Confusion({ c, name }) {
  const cell = (v, tone, label) => (
    <div className="rounded-lg p-2.5 text-center" style={{ background: tone }}>
      <p className="text-base font-semibold">{v}</p>
      <p className="text-[11px] text-muted">{label}</p>
    </div>
  )
  return (
    <div className="rounded-lg border border-line bg-ink/40 p-3">
      <p className="mb-2 truncate text-xs font-medium">{name}</p>
      <div className="grid grid-cols-2 gap-1.5">
        {cell(c.tn, '#34D3991a', 'True neg')}
        {cell(c.fp, '#FB923C22', 'False pos')}
        {cell(c.fn, '#F43F5E22', 'False neg')}
        {cell(c.tp, '#38BDF822', 'True pos')}
      </div>
    </div>
  )
}
