import type { Player } from '../PlayerExplorer/playerData'

export type ProfileFormat = 'Overall Career' | 'Test' | 'ODI' | 'T20I'
export type ProfileMetric = 'Average' | 'Strike Rate' | 'Runs'

export interface FormatStatistics {
  matches: number
  runs: number
  average: number
  strikeRate: number
  centuries: number
  highestScore: string
  wickets: number
  economy: number
  homeAverage: number
  awayAverage: number
  recentForm: number[]
  trend: { label: string; average: number; strikeRate: number; runs: number }[]
}

const illustrativeFormats: Record<'Test' | 'ODI' | 'T20I', FormatStatistics> = {
  Test: {
    matches: 123,
    runs: 9230,
    average: 46.9,
    strikeRate: 55.6,
    centuries: 30,
    highestScore: '254*',
    wickets: 0,
    economy: 0,
    homeAverage: 57.4,
    awayAverage: 49.2,
    recentForm: [64, 18, 102, 41, 77],
    trend: [
      { label: '2020', average: 36.7, strikeRate: 54.2, runs: 420 },
      { label: '2021', average: 38.2, strikeRate: 57.1, runs: 530 },
      { label: '2022', average: 43.6, strikeRate: 55.4, runs: 620 },
      { label: '2023', average: 63.4, strikeRate: 59.8, runs: 765 },
      { label: '2024', average: 41.2, strikeRate: 53.9, runs: 510 },
    ],
  },
  ODI: {
    matches: 295,
    runs: 13848,
    average: 58.2,
    strikeRate: 93.6,
    centuries: 50,
    highestScore: '183',
    wickets: 4,
    economy: 5.8,
    homeAverage: 54.8,
    awayAverage: 52.1,
    recentForm: [82, 12, 49, 108, 36],
    trend: [
      { label: '2020', average: 61.2, strikeRate: 90.4, runs: 431 },
      { label: '2021', average: 54.1, strikeRate: 92.1, runs: 512 },
      { label: '2022', average: 37.5, strikeRate: 88.6, runs: 302 },
      { label: '2023', average: 72.4, strikeRate: 99.1, runs: 1377 },
      { label: '2024', average: 58.7, strikeRate: 95.2, runs: 741 },
    ],
  },
  T20I: {
    matches: 120,
    runs: 4188,
    average: 48.7,
    strikeRate: 137.0,
    centuries: 1,
    highestScore: '122*',
    wickets: 4,
    economy: 8.1,
    homeAverage: 51.3,
    awayAverage: 45.6,
    recentForm: [29, 70, 9, 54, 41],
    trend: [
      { label: '2020', average: 30.8, strikeRate: 138.1, runs: 295 },
      { label: '2021', average: 38.7, strikeRate: 130.4, runs: 299 },
      { label: '2022', average: 55.8, strikeRate: 138.2, runs: 781 },
      { label: '2023', average: 42.6, strikeRate: 135.7, runs: 639 },
      { label: '2024', average: 48.1, strikeRate: 139.8, runs: 429 },
    ],
  },
}

export function getFormatStatistics(
  player: Player,
  format: ProfileFormat,
): FormatStatistics {
  if (format !== 'Overall Career') {
    const sample = illustrativeFormats[format]
    if (player.id === 'virat-kohli') return sample

    const matches = Math.max(1, Math.round(player.matches / 3))
    const runs = Math.round(player.runs / 3)
    return {
      ...sample,
      matches,
      runs,
      average: player.battingAverage ?? sample.average,
      strikeRate: player.strikeRate ?? sample.strikeRate,
      wickets: player.wickets === null ? 0 : Math.round(player.wickets / 3),
      economy: player.economy ?? sample.economy,
      highestScore: 'Illustrative',
    }
  }

  const total = ['Test', 'ODI', 'T20I'] as const
  const formats = total.filter((item) => player.formats.includes(item))
  const combined = formats.map((item) => illustrativeFormats[item])
  const matches = player.matches
  const runs = player.runs
  const average = player.battingAverage ?? combined[0]?.average ?? 0
  const strikeRate = player.strikeRate ?? combined[0]?.strikeRate ?? 0

  return {
    ...illustrativeFormats.Test,
    matches,
    runs,
    average,
    strikeRate,
    centuries: Math.max(0, Math.round(runs / 340)),
    highestScore: '254*',
    wickets: player.wickets ?? 0,
    economy: player.economy ?? 0,
    homeAverage: average + 4.6,
    awayAverage: Math.max(0, average - 3.6),
  }
}

export function getBreakdownStatistics(player: Player) {
  return (['Test', 'ODI', 'T20I'] as const)
    .filter((format) => player.formats.includes(format))
    .map((format) => {
      const sample = illustrativeFormats[format]
      return {
        format,
        matches: player.id === 'virat-kohli' ? sample.matches : Math.round(player.matches / 3),
        runs: player.id === 'virat-kohli' ? sample.runs : Math.round(player.runs / 3),
        average: player.id === 'virat-kohli' ? sample.average : player.battingAverage ?? sample.average,
      }
    })
}
