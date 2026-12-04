import type { LineChartPoint } from '../../components/charts/LineChart'

export type MatchFormat = 'All' | 'Test' | 'ODI' | 'T20I'
export type Discipline = 'Batting' | 'Bowling'

export interface MetricOption {
  label: string
  shortLabel: string
  domain: [number, number]
  ticks: number[]
  unit: string
}

export const matchFormats: MatchFormat[] = ['All', 'Test', 'ODI', 'T20I']

export const metrics: Record<Discipline, MetricOption[]> = {
  Batting: [
    { label: 'Batting Average', shortLabel: 'Average', domain: [20, 60], ticks: [20, 30, 40, 50, 60], unit: '' },
    { label: 'Strike Rate', shortLabel: 'Strike Rate', domain: [60, 120], ticks: [60, 75, 90, 105, 120], unit: '' },
    { label: 'Runs Scored (thousands)', shortLabel: 'Runs', domain: [0, 100], ticks: [0, 25, 50, 75, 100], unit: 'k' },
  ],
  Bowling: [
    { label: 'Bowling Average', shortLabel: 'Average', domain: [15, 45], ticks: [15, 22.5, 30, 37.5, 45], unit: '' },
    { label: 'Economy Rate', shortLabel: 'Economy', domain: [2, 8], ticks: [2, 3.5, 5, 6.5, 8], unit: '' },
    { label: 'Bowling Strike Rate', shortLabel: 'Strike Rate', domain: [20, 80], ticks: [20, 35, 50, 65, 80], unit: '' },
  ],
}

const battingValues: Record<MatchFormat, number[]> = {
  All: [36, 39, 38, 44, 47, 49, 52],
  Test: [34, 38, 36, 42, 44, 46, 49],
  ODI: [39, 42, 41, 46, 50, 52, 55],
  T20I: [31, 33, 36, 39, 42, 45, 47],
}

const bowlingValues: Record<MatchFormat, number[]> = {
  All: [34, 32, 31, 29, 27, 26, 24],
  Test: [37, 35, 34, 31, 30, 28, 27],
  ODI: [31, 30, 28, 27, 25, 24, 22],
  T20I: [42, 39, 37, 34, 31, 29, 26],
}

const years = ['2019', '2020', '2021', '2022', '2023', '2024', '2025']

export function getTrendData(
  discipline: Discipline,
  metricIndex: number,
  format: MatchFormat,
): LineChartPoint[] {
  const selectedMetric = metrics[discipline][metricIndex]
  const baseValues = (discipline === 'Batting' ? battingValues : bowlingValues)[format]
  const normalizedValues =
    metricIndex === 0
      ? baseValues
      : baseValues.map((value, index) => {
          const progress = index / (baseValues.length - 1)
          const normalized = (value - 20) / 40
          return selectedMetric.domain[0] + normalized * (selectedMetric.domain[1] - selectedMetric.domain[0]) + (progress - 0.5) * (selectedMetric.domain[1] - selectedMetric.domain[0]) * 0.08
        })

  return years.map((label, index) => ({
    label,
    value: Math.round(normalizedValues[index] * 10) / 10,
  }))
}

export interface Performer {
  player: string
  team: string
  format: Exclude<MatchFormat, 'All'>
  battingAverage: number
  strikeRate: number
  bowlingAverage: number
  economy: number
}

export const illustrativePerformers: Performer[] = [
  { player: 'V. Kohli', team: 'IND', format: 'ODI', battingAverage: 58.2, strikeRate: 93.4, bowlingAverage: 32.1, economy: 5.2 },
  { player: 'S. Smith', team: 'AUS', format: 'Test', battingAverage: 56.9, strikeRate: 54.8, bowlingAverage: 38.6, economy: 3.1 },
  { player: 'B. Azam', team: 'PAK', format: 'ODI', battingAverage: 56.7, strikeRate: 89.2, bowlingAverage: 41.3, economy: 5.7 },
  { player: 'K. Williamson', team: 'NZ', format: 'Test', battingAverage: 54.8, strikeRate: 51.6, bowlingAverage: 36.2, economy: 3.4 },
  { player: 'J. Root', team: 'ENG', format: 'Test', battingAverage: 50.9, strikeRate: 55.1, bowlingAverage: 44.8, economy: 3.5 },
  { player: 'R. Sharma', team: 'IND', format: 'T20I', battingAverage: 48.6, strikeRate: 139.8, bowlingAverage: 28.7, economy: 8.1 },
]
