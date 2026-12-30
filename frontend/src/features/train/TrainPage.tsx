import { useEffect, useState } from 'react'
import { Check, ChevronRight } from 'lucide-react'
import { messageOf, toDateInput } from '../../lib/format'
import { useLast } from '../../lib/useLast'
import { getTraining } from './api'
import type { Step, Training } from './api'
import { MODES, textOf } from './steps'
import './train.css'

/** Today's session with its steps, and the ways to practice for longer. */
export function TrainPage() {
  // Yesterday's session says nothing about today.
  const [last, setLast] = useLast<{ day: string; training: Training }>(
    'train',
    ({ day }) => day === toDateInput(new Date()),
  )
  const training = last?.training
  const [fresh, setFresh] = useState(false)
  const [error, setError] = useState('')
  const [asked, setAsked] = useState(0)

  useEffect(() => {
    let current = true
    getTraining().then(
      (latest) => {
        if (!current) return
        setLast({ day: toDateInput(new Date()), training: latest })
        setFresh(true)
        setError('')
      },
      (problem) => current && setError(messageOf(problem)),
    )
    return () => {
      current = false
    }
  }, [asked, setLast])

  // A tab left open overnight would still show yesterday's session.
  useEffect(() => {
    const refresh = () => {
      if (!document.hidden) setAsked((count) => count + 1)
    }
    document.addEventListener('visibilitychange', refresh)
    return () => document.removeEventListener('visibilitychange', refresh)
  }, [])

  return (
    <main className="page train">
      <div className="page-top">
        <h1>Train</h1>
        {training && training.streak > 1 && (
          <small>Practiced {training.streak} days in a row</small>
        )}
      </div>
      {error ? (
        <div className="empty">
          <p className="error" role="alert">{error}</p>
          <button type="button" className="go" onClick={() => setAsked(asked + 1)}>
            Try again
          </button>
        </div>
      ) : training ? (
        <div className={fresh ? 'session' : 'session stale'} aria-busy={!fresh}>
          <Session steps={training.steps} />
        </div>
      ) : (
        <div className="session-shape skeleton loading" aria-busy="true" aria-label="Loading today's session" />
      )}
      <section>
        <h2>Practice for longer</h2>
        <ul>
          {MODES.map(({ name, about, to }) => (
            <li key={name}>
              <a className="train-row" href={to}>
                <span>
                  <b>{name}</b>
                  <small>{about}</small>
                </span>
                <ChevronRight size={18} aria-hidden="true" />
              </a>
            </li>
          ))}
        </ul>
      </section>
    </main>
  )
}

function Session({ steps }: { steps: Step[] }) {
  const today = steps.filter((step) => step.total > 0)
  const next = today.find((step) => step.done < step.total)
  const later = steps.map((step) => textOf(step).later?.(step)).filter(Boolean).join(' ')
  if (today.length === 0) {
    return (
      <section>
        <h2>{later ? 'Nothing to do today' : 'Nothing to practice yet'}</h2>
        <p className="muted">
          {later || "Puzzles are made from your own mistakes, once your games are analyzed."}
        </p>
        <a href="#/">Go to your games</a>
      </section>
    )
  }
  return (
    <section>
      <h2>{next ? "Today's session" : "You're done for today"}</h2>
      {!next && later && <p className="muted" role="status">{later}</p>}
      <ol>
        {today.map((step) => (
          <li key={step.key}>
            <StepRow step={step} />
          </li>
        ))}
      </ol>
      {next && (
        <a className="go" href={textOf(next).to(next)}>
          {today.some((step) => step.done > 0) ? "Continue today's session" : "Start today's session"}
        </a>
      )}
    </section>
  )
}

function StepRow({ step }: { step: Step }) {
  const { title, note, to } = textOf(step)
  const done = step.done >= step.total
  const words = (
    <span>
      <b>{title(step)}</b>
      <small>{note(step)}</small>
    </span>
  )
  if (done) {
    return (
      <div className="train-row done">
        {words}
        <span className="text-best">
          <Check size={18} aria-hidden="true" /> Done
        </span>
      </div>
    )
  }
  return (
    <a className="train-row" href={to(step)}>
      {words}
      <ChevronRight size={18} aria-hidden="true" />
    </a>
  )
}
