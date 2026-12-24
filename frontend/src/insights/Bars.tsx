import type { Bar, BarGroup } from './api'
import { count, rateText } from './numbers'
import { useChartFocus } from './useChartFocus'

const rate = (bar: Bar) => (bar.moves ? bar.bad / bar.moves : 0)

function describe(bar: Bar): string {
  return (
    `${bar.bad.toLocaleString('en')} of ${count(bar.moves, 'move')}:` +
    ` ${count(bar.blunders, 'blunder')}, ${count(bar.bad - bar.blunders, 'mistake')}`
  )
}

/** How often moves were bad, one bar per kind of move. All groups share one scale. */
export function Bars({ groups }: { groups: BarGroup[] }) {
  const all = groups.flatMap((group) => group.bars)
  const most = Math.max(0.01, ...all.filter((bar) => bar.enough).map(rate))
  const { active, setActive, chart } = useChartFocus(all.length)
  const label = groups
    .map(({ title, bars }) => {
      const values = bars.map((bar) => `${bar.name} ${bar.enough ? rateText(bar) : 'too few moves'}`)
      return `${title}: ${values.join(', ')}`
    })
    .join('. ')

  return (
    <div className="bars" role="img" aria-label={label} {...chart}>
      {groups.map(({ title, bars }) => (
        <div key={title}>
          <h3>{title}</h3>
          {bars.map((bar) => {
            const index = all.indexOf(bar)
            return (
              <div
                key={bar.name}
                className={active === index ? 'bar-row active' : 'bar-row'}
                onMouseEnter={() => setActive(index)}
              >
                <span className="bar-name">{bar.name}</span>
                <span className="bar-track">
                  {bar.enough ? (
                    <>
                      <i
                        className={bar.main ? 'main' : undefined}
                        style={{ width: `calc((100% - 48px) * ${rate(bar) / most})` }}
                      />
                      <b>{rateText(bar)}</b>
                    </>
                  ) : (
                    <small>Too few moves</small>
                  )}
                </span>
                {active === index && <span className="tip">{describe(bar)}</span>}
              </div>
            )
          })}
        </div>
      ))}
    </div>
  )
}
