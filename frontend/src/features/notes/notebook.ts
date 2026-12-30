import { messageOf } from '../../lib/format'
import type { Note, Notes } from './api'

const PAUSE_MS = 800

export interface Shown {
  loaded: boolean
  notes: Notes
  /** Written during this visit, so they don't have to be hidden from the user. */
  written: ReadonlySet<number>
  unsaved: ReadonlySet<number>
  /** What went wrong with loading or saving, or empty. */
  problem: string
}

/** Where notes come from and go to. Replaced in tests. */
export interface Storage {
  load: () => Promise<Notes>
  save: (ply: number, note: Note) => Promise<void>
  drafts: () => Notes
  keepDraft: (ply: number, note?: Note) => void
}

export const isEmpty = (note?: Note) => !note || (!note.text.trim() && !note.line.length)

const same = (one: Note | undefined, two: Note) =>
  (isEmpty(one) && isEmpty(two)) ||
  (one?.text.trim() === two.text.trim() && one.line.join() === two.line.join())

/** The notes of one game. Saves by itself, and keeps a draft of everything until it has. */
export class Notebook {
  private shown: Shown = {
    loaded: false, notes: {}, written: new Set(), unsaved: new Set(), problem: '',
  }
  private listeners = new Set<() => void>()
  private sending = new Set<number>()
  private timer: ReturnType<typeof setTimeout> | undefined
  private storage: Storage

  constructor(storage: Storage) {
    this.storage = storage
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => {
      this.listeners.delete(listener)
    }
  }

  current = () => this.shown

  private update(change: Partial<Shown>) {
    this.shown = { ...this.shown, ...change }
    this.listeners.forEach((listener) => listener())
  }

  load = async () => {
    this.update({ problem: '' })
    let saved: Notes
    try {
      saved = await this.storage.load()
    } catch (error) {
      if (!this.shown.loaded) this.update({ problem: messageOf(error) })
      return
    }
    const unsaved = new Set(this.shown.unsaved)
    for (const [ply, draft] of Object.entries(this.storage.drafts())) {
      if (same(saved[+ply], draft)) this.storage.keepDraft(+ply)
      else unsaved.add(+ply)
    }
    // What was typed here is newer than the draft it left, and both beat the server.
    const newer = Object.fromEntries(
      [...unsaved].map((ply) => [ply, this.shown.notes[ply] ?? this.storage.drafts()[ply]]),
    )
    this.update({ loaded: true, notes: { ...saved, ...newer }, unsaved })
    this.flush()
  }

  change = (ply: number, note: Note) => {
    this.storage.keepDraft(ply, note)
    this.update({
      notes: { ...this.shown.notes, [ply]: note },
      written: new Set([...this.shown.written, ply]),
      unsaved: new Set([...this.shown.unsaved, ply]),
    })
    clearTimeout(this.timer)
    this.timer = setTimeout(this.flush, PAUSE_MS)
  }

  /** Sends everything that isn't saved yet. */
  flush = () => {
    clearTimeout(this.timer)
    for (const ply of this.shown.unsaved) this.send(ply)
  }

  /** One at a time for each note, so an older text can't arrive after a newer one. */
  private async send(ply: number) {
    if (this.sending.has(ply)) return
    this.sending.add(ply)
    const sent = this.shown.notes[ply]
    let failed = false
    try {
      await this.storage.save(ply, sent)
      if (this.shown.notes[ply] === sent) {
        this.storage.keepDraft(ply)
        const unsaved = new Set(this.shown.unsaved)
        unsaved.delete(ply)
        this.update({ unsaved, problem: '' })
      }
    } catch (error) {
      failed = true
      this.update({ problem: messageOf(error) })
    }
    this.sending.delete(ply)
    if (!failed && this.shown.unsaved.has(ply)) this.send(ply)
  }
}
