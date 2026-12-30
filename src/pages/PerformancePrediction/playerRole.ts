/**
 * Role normalization and prediction-target routing for verified player
 * `playing_role` metadata.
 *
 * Role strings come from the backend's verified profile metadata, which is
 * normalized by `backend/app/services/player_profile.py` into a small canonical
 * vocabulary (for example `Batter`, `Bowler`, `All-rounder`,
 * `Bowling all-rounder`, `Batting all-rounder`, `Wicketkeeper`,
 * `Wicketkeeper-batter`, `Batter / Wicketkeeper`). Real database values also
 * include compound forms such as `All-rounder / Wicketkeeper` and
 * `Wicketkeeper-batter / All-rounder`.
 *
 * The role is only ever taken from verified metadata. It is never inferred
 * from player names, statistics or unrelated fields, and an unknown or
 * missing role keeps the existing default (batting runs) while disclosing
 * that the role is unknown.
 */

export type PlayerRoleCategory =
  | 'batter'
  | 'bowler'
  | 'all-rounder'
  | 'wicketkeeper'
  | 'unknown'

export type PredictionTarget = 'runs' | 'wickets'

export interface NormalizedPlayerRole {
  /** Behavioural category used to route the primary prediction metric. */
  category: PlayerRoleCategory
  /**
   * Honest, human-readable label. The cleaned source value when present;
   * a neutral label for missing/unknown roles so the UI never implies a
   * verified role that is not in the metadata.
   */
  label: string
  /** True only when verified `playing_role` metadata was supplied. */
  hasVerifiedRole: boolean
}

export interface PredictionTargetPlan {
  /** Prediction target that should be presented as the primary result. */
  primary: PredictionTarget
  /** Prediction target that should be presented alongside the primary one. */
  secondary: PredictionTarget | null
  /**
   * True when the player's role calls for a bowling (wickets) result that the
   * connected backend does not yet serve. The UI must disclose this instead of
   * substituting a runs value.
   */
  missingWicketPrediction: boolean
  /** Normalized role, for display. */
  role: NormalizedPlayerRole
}

/**
 * Canonical single-role tokens recognised by the normalizer. Matching is
 * exact-token based (after lowercasing and splitting on separators) rather
 * than arbitrary substring matching, so an unknown verbatim value like
 * "Occasional leg spinner" is not misclassified.
 */
const ROLE_TOKENS: ReadonlyMap<string, PlayerRoleCategory> = new Map([
  ['batter', 'batter'],
  ['batting', 'batter'],
  ['batsman', 'batter'],
  ['batsmen', 'batter'],
  ['bowler', 'bowler'],
  ['bowling', 'bowler'],
  ['pacer', 'bowler'],
  ['spinner', 'bowler'],
  ['allrounder', 'all-rounder'],
  ['all-round', 'all-rounder'],
  ['rounder', 'all-rounder'],
  ['wicketkeeper', 'wicketkeeper'],
  ['wicket-keeper', 'wicketkeeper'],
  ['wicket', 'wicketkeeper'],
  ['keeper', 'wicketkeeper'],
])

function roleTokens(value: string): string[] {
  return value
    .toLowerCase()
    .replace(/[()]/g, ' ')
    .replace(/[/,;|]/g, ' ')
    .replace(/[\u2010-\u2015]/g, '-')
    .split(/\s+/)
    .map((token) => token.trim())
    .filter(Boolean)
}

interface DetectedRoles {
  hasBatter: boolean
  hasBowler: boolean
  hasAllRounder: boolean
  hasWicketkeeper: boolean
}

function detectRoles(tokens: readonly string[]): DetectedRoles {
  const joined = tokens.join(' ')
  const roles: DetectedRoles = {
    hasBatter: false,
    hasBowler: false,
    hasAllRounder: false,
    hasWicketkeeper: false,
  }

  // Hyphenated compounds are split on "-" so "wicketkeeper-batter",
  // "all-rounder" and "wicket-keeper" all expose their components.
  const parts = joined
    .split(/[\s-]+/)
    .map((part) => part.trim())
    .filter(Boolean)

  for (const part of parts) {
    const category = ROLE_TOKENS.get(part)
    if (category === 'batter') roles.hasBatter = true
    if (category === 'bowler') roles.hasBowler = true
    if (category === 'all-rounder') roles.hasAllRounder = true
    if (category === 'wicketkeeper') roles.hasWicketkeeper = true
  }

  return roles
}

function classify(detected: DetectedRoles): PlayerRoleCategory {
  // An all-rounder genuinely has both batting and bowling capability; this is
  // checked first so compound values like "Wicketkeeper-batter / All-rounder"
  // are treated as all-rounders.
  if (detected.hasAllRounder) return 'all-rounder'
  if (detected.hasWicketkeeper) return 'wicketkeeper'
  if (detected.hasBowler) return 'bowler'
  if (detected.hasBatter) return 'batter'
  return 'unknown'
}

function cleanRoleLabel(value: string): string {
  return value.replace(/\s+/g, ' ').trim()
}

/**
 * Normalize a verified `playing_role` value into a category and display label.
 *
 * `null`, `undefined`, blank strings and unrecognized values return the
 * `unknown` category with an honest label. The existing default prediction
 * (batting runs) is preserved for these players.
 */
export function normalizePlayerRole(
  playingRole: string | null | undefined,
): NormalizedPlayerRole {
  if (typeof playingRole !== 'string') {
    return { category: 'unknown', label: 'Role unknown', hasVerifiedRole: false }
  }

  const cleaned = cleanRoleLabel(playingRole)
  if (!cleaned) {
    return { category: 'unknown', label: 'Role unknown', hasVerifiedRole: false }
  }

  const category = classify(detectRoles(roleTokens(cleaned)))
  if (category === 'unknown') {
    // Preserve the verified value verbatim so the UI stays honest about what
    // the source actually says, while still reporting that it could not be
    // classified.
    return { category: 'unknown', label: cleaned, hasVerifiedRole: true }
  }

  return { category, label: cleaned, hasVerifiedRole: true }
}

/**
 * Decide which prediction targets to present for a normalized role, given the
 * targets the connected backend can actually produce.
 *
 * The backend currently serves only a batting-runs regression model (one
 * `predicted_runs` output per format); no wicket-prediction model or endpoint
 * exists. Rather than fabricating a wicket value, bowling-focused and
 * all-rounder roles surface `missingWicketPrediction` so the UI can explain
 * the limitation honestly.
 */
export function planPredictionTargets(
  role: NormalizedPlayerRole,
): PredictionTargetPlan {
  switch (role.category) {
    case 'bowler':
      return {
        primary: 'wickets',
        secondary: null,
        missingWicketPrediction: true,
        role,
      }
    case 'all-rounder':
      return {
        primary: 'runs',
        secondary: 'wickets',
        missingWicketPrediction: true,
        role,
      }
    case 'wicketkeeper':
      // Wicketkeepers use the batting-focused prediction. There is no
      // separate wicketkeeping model in the backend.
      return {
        primary: 'runs',
        secondary: null,
        missingWicketPrediction: false,
        role,
      }
    case 'batter':
    case 'unknown':
    default:
      // Unknown/missing roles preserve the existing default (batting runs).
      return {
        primary: 'runs',
        secondary: null,
        missingWicketPrediction: false,
        role,
      }
  }
}
