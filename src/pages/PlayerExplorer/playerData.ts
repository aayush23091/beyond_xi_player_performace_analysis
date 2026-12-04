export type PlayerRole =
  | 'Batter'
  | 'Bowler'
  | 'All-rounder'
  | 'Wicketkeeper'

export interface Player {
  id: string
  name: string
  country: string
  role: PlayerRole
  formats: ('Test' | 'ODI' | 'T20I')[]
  matches: number
  runs: number
  battingAverage: number | null
  strikeRate: number | null
  wickets: number | null
  economy: number | null
  bowlingAverage: number | null
}

export const players: Player[] = [
  {
    id: 'virat-kohli',
    name: 'Virat Kohli',
    country: 'IND',
    role: 'Batter',
    formats: ['Test', 'ODI', 'T20I'],
    matches: 538,
    runs: 27134,
    battingAverage: 52.8,
    strikeRate: 93.4,
    wickets: 8,
    economy: 6.2,
    bowlingAverage: 42.6,
  },
  {
    id: 'joe-root',
    name: 'Joe Root',
    country: 'ENG',
    role: 'Batter',
    formats: ['Test', 'ODI'],
    matches: 352,
    runs: 20120,
    battingAverage: 49.4,
    strikeRate: 78.6,
    wickets: 67,
    economy: 3.9,
    bowlingAverage: 44.1,
  },
  {
    id: 'kane-williamson',
    name: 'Kane Williamson',
    country: 'NZ',
    role: 'Batter',
    formats: ['Test', 'ODI', 'T20I'],
    matches: 360,
    runs: 18268,
    battingAverage: 48.9,
    strikeRate: 81.2,
    wickets: 37,
    economy: 4.8,
    bowlingAverage: 40.2,
  },
  {
    id: 'steve-smith',
    name: 'Steve Smith',
    country: 'AUS',
    role: 'Batter',
    formats: ['Test', 'ODI'],
    matches: 341,
    runs: 16410,
    battingAverage: 49.8,
    strikeRate: 84.1,
    wickets: 18,
    economy: 4.4,
    bowlingAverage: 41.8,
  },
  {
    id: 'jos-buttler',
    name: 'Jos Buttler',
    country: 'ENG',
    role: 'Wicketkeeper',
    formats: ['ODI', 'T20I'],
    matches: 362,
    runs: 11245,
    battingAverage: 37.2,
    strikeRate: 118.4,
    wickets: null,
    economy: null,
    bowlingAverage: null,
  },
  {
    id: 'ben-stokes',
    name: 'Ben Stokes',
    country: 'ENG',
    role: 'All-rounder',
    formats: ['Test', 'ODI'],
    matches: 264,
    runs: 10582,
    battingAverage: 36.4,
    strikeRate: 86.3,
    wickets: 220,
    economy: 3.4,
    bowlingAverage: 32.6,
  },
  {
    id: 'pat-cummins',
    name: 'Pat Cummins',
    country: 'AUS',
    role: 'Bowler',
    formats: ['Test', 'ODI'],
    matches: 207,
    runs: 1980,
    battingAverage: null,
    strikeRate: null,
    wickets: 475,
    economy: 3.1,
    bowlingAverage: 23.8,
  },
  {
    id: 'jasprit-bumrah',
    name: 'Jasprit Bumrah',
    country: 'IND',
    role: 'Bowler',
    formats: ['Test', 'ODI', 'T20I'],
    matches: 199,
    runs: 334,
    battingAverage: null,
    strikeRate: null,
    wickets: 425,
    economy: 4.5,
    bowlingAverage: 21.3,
  },
]

export const playerCountries = [...new Set(players.map((player) => player.country))].sort()
export const playerRoles: PlayerRole[] = [
  'Batter',
  'Bowler',
  'All-rounder',
  'Wicketkeeper',
]
