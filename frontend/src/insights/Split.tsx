import type { Part } from './api'

/** One whole split into parts, with each count on its part when it fits. */
export function Split({ parts }: { parts: Part[] }) {
  const total = parts.reduce((sum, part) => sum + part.count, 0)
  return (
    <div
      className="split"
      role="img"
      aria-label={parts.map(({ name, count }) => `${name}: ${count} of ${total}`).join(', ')}
    >
      <div className="split-bar">
        {parts.map(
          ({ name, count }, index) =>
            count > 0 && (
              <span key={name} className={`part-${index}`} style={{ flexGrow: count }} title={`${name}: ${count}`}>
                {count / total >= 0.08 && count}
              </span>
            ),
        )}
      </div>
      <ul>
        {parts.map(({ name, count }, index) => (
          <li key={name}>
            <i className={`part-${index}`} />
            {name}
            {count / total < 0.08 && ` ${count}`}
          </li>
        ))}
      </ul>
    </div>
  )
}
