export type Leaderboard = {
  date: string | null
  previousDate: string | null
  nextDate: string | null
  entries: {
    rank: number
    handle: string
    netPnl: string
    playerFills: number
    automaticFills: number
  }[]
}
