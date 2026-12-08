export const leaderboardPath = (date?: string) =>
  date ? `/leaderboard?${new URLSearchParams({ date })}` : '/leaderboard'
