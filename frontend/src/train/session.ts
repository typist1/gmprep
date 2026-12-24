/** At the end of an address that was opened from today's session. */
export const IN_SESSION = '?session=1'

export const inSession = (hash: string): boolean => hash.endsWith(IN_SESSION)
