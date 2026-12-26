import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'

vi.mock('../../services/players', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../services/players')>()
  return {
    ...actual,
    getPlayerDirectory: vi.fn(),
  }
})

vi.mock('./predictionService', () => ({
  requestPrediction: vi.fn(),
}))

import { getPlayerDirectory } from '../../services/players'
import { ApiError, NetworkError, TimeoutError } from '../../lib/apiClient'
import { requestPrediction } from './predictionService'
import PerformancePredictionPage from './PerformancePredictionPage'
import type { PlayerDirectoryResponse } from '../../types/api'
import type { PredictionRequest, PredictionResponse } from './predictionTypes'

const mockedGetPlayerDirectory = vi.mocked(getPlayerDirectory)
const mockedRequestPrediction = vi.mocked(requestPrediction)

const directoryResponse: PlayerDirectoryResponse = {
  items: [
    { player_id: 'kohli-1', source_names: ['V Kohli'] },
    { player_id: 'root-2', source_names: ['J Root'] },
  ],
  total_items: 2,
  limit: 10,
  offset: 0,
}

const predictionResponse: PredictionResponse = {
  prediction_id: 'a1b2c3d4-e5f6-7890-abcd-ef1234567890',
  player_id: 'kohli-1',
  format: 'odi',
  predicted_runs: 34.6,
  generated_at: '2026-12-04T15:15:00Z',
  model: {
    model_type: 'sklearn.ensemble.RandomForestRegressor',
    model_version: '2026-12-04',
    artifact_sha256: 'c28381931fb2b26eb2804bdaea0bdd0e6c242ab3a7569cc06543b2b135eac917',
    feature_schema_version: 'prediction_features.v1',
  },
  feature_provenance: {
    source_revision: 1,
    history_cutoff_exclusive: '2026-12-02',
    prior_format_innings: 18,
  },
  explanation_status: 'available',
  explanation_error_code: null,
  explanation: {
    method: 'shap_tree',
    output_scale: 'predicted_runs',
    expected_value: 27.1,
    additivity_residual: 0.00001,
    contributions: [
      { feature: 'runs_mean_last_5', feature_value: 34.2, shap_value: 3.8 },
      { feature: 'career_average_before', feature_value: 52.4, shap_value: -1.2 },
    ],
  },
}

function renderPage() {
  return render(<PerformancePredictionPage />)
}

async function loadDirectory() {
  mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
  await waitFor(() =>
    expect(screen.getByRole('option', { name: 'V Kohli' })).toBeInTheDocument(),
  )
}

function selectPlayer(value: string) {
  const select = screen.getByRole('combobox', { name: /player/i })
  fireEvent.change(select, { target: { value } })
}

function selectFormat(value: string) {
  const select = screen.getByRole('combobox', { name: /format/i })
  fireEvent.change(select, { target: { value } })
}

function setDate(value: string) {
  const input = screen.getByLabelText(/match start date/i)
  fireEvent.change(input, { target: { value } })
}

function setInnings(value: string) {
  const input = screen.getByLabelText(/innings number/i)
  fireEvent.change(input, { target: { value } })
}

function setOpposition(value: string) {
  const input = screen.getByLabelText(/opposition/i)
  fireEvent.change(input, { target: { value } })
}

function setVenue(value: string) {
  const select = screen.getByLabelText(/venue/i)
  fireEvent.change(select, { target: { value } })
}

function clearVenue() {
  fireEvent.click(screen.getByRole('button', { name: /clear venue/i }))
}

function submit() {
  const button = screen.getByRole('button', { name: /generate prediction/i })
  const form = button.closest('form') ?? (button as HTMLButtonElement).form
  fireEvent.submit(form!)
  return button
}

beforeEach(() => {
  mockedGetPlayerDirectory.mockReset()
  mockedRequestPrediction.mockReset()
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('PerformancePredictionPage', () => {
  it('loads the real player directory and offers canonical player ids', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    renderPage()

    await loadDirectory()
    expect(screen.getByRole('option', { name: 'J Root' })).toBeInTheDocument()
  })

  it('shows a loading state while the directory loads', async () => {
    let resolveDirectory: (value: PlayerDirectoryResponse) => void
    mockedGetPlayerDirectory.mockReturnValue(
      new Promise((resolve) => {
        resolveDirectory = resolve
      }),
    )
    renderPage()
    expect(screen.getByText(/loading player directory/i)).toBeInTheDocument()
    resolveDirectory!(directoryResponse)
    await waitFor(() =>
      expect(screen.getByRole('option', { name: 'V Kohli' })).toBeInTheDocument(),
    )
  })

  it('disables submit when the directory fails to load', async () => {
    mockedGetPlayerDirectory.mockRejectedValue(new Error('down'))
    renderPage()
    await waitFor(() =>
      expect(screen.getByText(/the player directory could not be loaded/i)).toBeInTheDocument(),
    )
    expect(screen.getByRole('button', { name: /generate prediction/i })).toBeDisabled()
  })

  it('submits the exact backend request contract', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    submit()

    await waitFor(() =>
      expect(mockedRequestPrediction).toHaveBeenCalledWith(
        expect.objectContaining({
          player_id: 'kohli-1',
          format: 'odi',
          match_start_date: '2026-12-15',
          innings_number: 1,
          opposition_team_id: null,
          venue_id: null,
          venue_name: null,
        }),
      ),
    )

    const body = mockedRequestPrediction.mock.calls[0][0] as PredictionRequest
    expect(body).toEqual({
      player_id: 'kohli-1',
      format: 'odi',
      match_start_date: '2026-12-15',
      innings_number: 1,
      opposition_team_id: null,
      venue_id: null,
      venue_name: null,
    })
  })

  it('maps the display format to lowercase in the request payload', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('test')
    setDate('2026-12-15')
    submit()

    await waitFor(() =>
      expect(mockedRequestPrediction).toHaveBeenCalledWith(
        expect.objectContaining({ format: 'test' }),
      ),
    )
  })

  it('requires date and innings fields before calling the API', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    submit()

    await waitFor(() =>
      expect(screen.getByText(/enter a valid match start date/i)).toBeInTheDocument(),
    )
    expect(mockedRequestPrediction).not.toHaveBeenCalled()

    setDate('2026-12-15')
    setInnings('0')
    submit()

    await waitFor(() =>
      expect(screen.getByText(/innings number must be at least 1/i)).toBeInTheDocument(),
    )
    expect(mockedRequestPrediction).not.toHaveBeenCalled()
  })

  it('sends a null venue pair when both venue fields are blank', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    submit()

    await waitFor(() =>
      expect(mockedRequestPrediction).toHaveBeenCalledWith(
        expect.objectContaining({ venue_id: null, venue_name: null }),
      ),
    )
  })

  it('defaults venue submission to null for both fields', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    submit()

    await waitFor(() =>
      expect(mockedRequestPrediction).toHaveBeenCalledWith(
        expect.objectContaining({ venue_id: null, venue_name: null }),
      ),
    )
  })

  it('clears venue selection to null for both fields', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    setVenue('')
    clearVenue()
    submit()

    await waitFor(() =>
      expect(mockedRequestPrediction).toHaveBeenCalledWith(
        expect.objectContaining({ venue_id: null, venue_name: null }),
      ),
    )
  })

  it('does not expose arbitrary free-text venue inputs', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()

    expect(screen.queryByPlaceholderText(/canonical venue ID/i)).toBeNull()
    expect(screen.queryByPlaceholderText(/canonical venue name/i)).toBeNull()

    const venueSelect = screen.getByLabelText(/venue/i)
    expect(within(venueSelect).getAllByRole('option')).toHaveLength(1)
    expect(within(venueSelect).getByRole('option', { name: /not specified/i })).toBeInTheDocument()
  })

  it('does not submit an arbitrary venue value', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    setVenue('arbitrary-venue-id')
    submit()

    await waitFor(() =>
      expect(mockedRequestPrediction).toHaveBeenCalledWith(
        expect.objectContaining({ venue_id: null, venue_name: null }),
      ),
    )
  })

  it('trims opposition whitespace before submission', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    setOpposition('  India  ')
    submit()

    await waitFor(() =>
      expect(mockedRequestPrediction).toHaveBeenCalledWith(
        expect.objectContaining({ opposition_team_id: 'India' }),
      ),
    )
  })

  it('submits null for empty or whitespace-only opposition', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    setOpposition('   ')
    submit()

    await waitFor(() =>
      expect(mockedRequestPrediction).toHaveBeenCalledWith(
        expect.objectContaining({ opposition_team_id: null }),
      ),
    )
  })

  it('renders a successful prediction response with actual fields', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    submit()

    await waitFor(() =>
      expect(screen.getAllByText(/34\.60 runs/).length).toBeGreaterThanOrEqual(1),
    )
    expect(
      screen.getAllByText(/sklearn\.ensemble\.RandomForestRegressor/).length,
    ).toBeGreaterThanOrEqual(1)
    expect(
      screen.getAllByText(/2026-12-04/).length,
    ).toBeGreaterThanOrEqual(1)
    expect(
      screen.getAllByText(/c2838193/).length,
    ).toBeGreaterThanOrEqual(1)
    expect(
      screen.getAllByText(/prediction_features\.v1/).length,
    ).toBeGreaterThanOrEqual(1)
    expect(
      screen.getAllByText(/2026-12-02/).length,
    ).toBeGreaterThanOrEqual(1)
    expect(screen.getByText(/18 prior format innings/)).toBeInTheDocument()
  })

  it('renders SHAP contributions when the explanation is available', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    submit()

    await waitFor(() => expect(screen.getByText(/expected value/i)).toBeInTheDocument())
    expect(screen.getByText(/27\.10 runs/)).toBeInTheDocument()
    expect(screen.getByText(/runs_mean_last_5/)).toBeInTheDocument()
    expect(screen.getByText(/34\.20/)).toBeInTheDocument()
    expect(screen.getByText(/increases prediction/i)).toBeInTheDocument()
    expect(screen.getByText(/decreases prediction/i)).toBeInTheDocument()
    expect(screen.getByText(/not causal effects/i)).toBeInTheDocument()
    expect(screen.getAllByText(/predicted-run units/i).length).toBeGreaterThanOrEqual(1)
  })

  it('shows the prediction normally when the explanation is unavailable', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue({
      ...predictionResponse,
      explanation_status: 'unavailable',
      explanation_error_code: 'shap_calculation_failed',
      explanation: null,
    })
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    submit()

    await waitFor(() =>
      expect(screen.getAllByText(/34\.60 runs/).length).toBeGreaterThanOrEqual(1),
    )
    expect(screen.getByText(/the model explanation could not be generated/i)).toBeInTheDocument()
    expect(screen.getByText(/shap_calculation_failed/)).toBeInTheDocument()
    expect(screen.getByText(/this does not mean the prediction failed/i)).toBeInTheDocument()
    expect(
      screen.queryByText(/unknown player|network error|timed out|inference or persistence|required prediction dependency|invalid prediction context/i),
    ).toBeNull()
  })

  it.each([
    [404, 'Player not found', /unknown player/i],
    [409, 'No compatible model for the requested format', /no trained model is available/i],
    [422, 'match_start_date must be later than', /invalid prediction context/i],
    [500, 'Model inference failed', /prediction inference or persistence failed/i],
    [503, 'Model registry unavailable', /required prediction dependency is unavailable/i],
  ] as const)('handles %i errors', async (status, detail, messageMatcher) => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockRejectedValue(new ApiError(status, detail))
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    submit()

    await waitFor(() => expect(screen.getByText(messageMatcher)).toBeInTheDocument())
    expect(screen.queryAllByText(/34\.60 runs/).length).toBe(0)
  })

  it('handles network errors', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockRejectedValue(
      new NetworkError(new Error('connect ECONNREFUSED')),
    )
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    submit()

    await waitFor(() =>
      expect(screen.getByText(/network error/i)).toBeInTheDocument(),
    )
  })

  it('handles timeout errors', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockRejectedValue(new TimeoutError())
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    submit()

    await waitFor(() => expect(screen.getByText(/the request timed out/i)).toBeInTheDocument())
  })

  it('shows loading state while the request is in flight', async () => {
    let resolveRequest!: (value: PredictionResponse) => void
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockReturnValue(
      new Promise((resolve) => {
        resolveRequest = resolve
      }),
    )
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    const button = submit()

    expect(button).toBeDisabled()
    expect(screen.getByRole('button', { name: /generating/i })).toBeInTheDocument()
    expect(screen.queryAllByText(/34\.60 runs/).length).toBe(0)

    resolveRequest(predictionResponse)
    await waitFor(() =>
      expect(screen.getAllByText(/34\.60 runs/).length).toBeGreaterThanOrEqual(1),
    )
  })

  it('retries the last request when the user clicks retry', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction
      .mockRejectedValueOnce(new ApiError(404, 'Player not found'))
      .mockResolvedValueOnce(predictionResponse)
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    submit()

    await waitFor(() =>
      expect(screen.getByText(/unknown player/i)).toBeInTheDocument(),
    )

    const retryButton = screen.getByRole('button', { name: /retry/i })
    fireEvent.click(retryButton)

    await waitFor(() => expect(mockedRequestPrediction).toHaveBeenCalledTimes(2))
    await waitFor(() =>
      expect(screen.getAllByText(/34\.60 runs/).length).toBeGreaterThanOrEqual(1),
    )
  })

  it('does not render illustrative prediction content', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    selectPlayer('kohli-1')
    selectFormat('odi')
    setDate('2026-12-15')
    setInnings('1')
    submit()

    await waitFor(() =>
      expect(screen.getAllByText(/34\.60 runs/).length).toBeGreaterThanOrEqual(1),
    )

    expect(screen.queryByText(/projected next innings/i)).toBeNull()
    expect(screen.queryByText(/projected strike rate/i)).toBeNull()
    expect(screen.queryByText(/uncertainty band/i)).toBeNull()
    expect(screen.queryByText(/next\+3/i)).toBeNull()
    expect(screen.queryByText(/confidence/i)).toBeNull()
    expect(screen.queryByText(/training-pending/i)).toBeNull()
    expect(screen.queryByText(/illustrative/i)).toBeNull()
  })
})
