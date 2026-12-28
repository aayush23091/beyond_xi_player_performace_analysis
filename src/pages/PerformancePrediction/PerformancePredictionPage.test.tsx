import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'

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
}

async function openPlayerPicker() {
  const trigger = screen.getByRole('button', { name: /player:\s*select player/i })
  fireEvent.click(trigger)
  await waitFor(() =>
    expect(screen.getByRole('option', { name: /V Kohli/i })).toBeInTheDocument(),
  )
}

async function selectPlayer(name: string) {
  if (!screen.queryByRole('listbox', { name: /player players/i })) {
    await openPlayerPicker()
  }
  fireEvent.click(screen.getByRole('option', { name: new RegExp(name, 'i') }))
}

async function searchAndSelectPlayer(query: string, name: string) {
  if (!screen.queryByRole('listbox', { name: /player players/i })) {
    fireEvent.click(screen.getByRole('button', { name: /player:\s*select player/i }))
  }
  const searchInput = screen.getByLabelText(/search player players/i)
  fireEvent.change(searchInput, { target: { value: query } })
  await waitFor(
    () =>
      expect(mockedGetPlayerDirectory).toHaveBeenCalledWith(
        expect.objectContaining({ q: query }),
      ),
    { timeout: 2000 },
  )
  await waitFor(() =>
    expect(screen.getByRole('option', { name: new RegExp(name, 'i') })).toBeInTheDocument(),
  )
  fireEvent.click(screen.getByRole('option', { name: new RegExp(name, 'i') }))
}

function selectFormat(value: string) {
  const select = screen.getByRole('combobox', { name: /format/i })
  fireEvent.change(select, { target: { value } })
}

function setDate(value: string) {
  const input = screen.getByLabelText(/match start date/i)
  fireEvent.change(input, { target: { value } })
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
  it('loads the player directory on picker open and offers canonical player ids', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    renderPage()

    await openPlayerPicker()
    expect(screen.getByRole('option', { name: /J Root/i })).toBeInTheDocument()
    expect(mockedGetPlayerDirectory).toHaveBeenCalledWith(
      expect.objectContaining({ limit: expect.any(Number), offset: 0 }),
    )
  })

  it('searches the full directory server-side rather than a fixed list', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    renderPage()

    await searchAndSelectPlayer('Kohli', 'V Kohli')
    expect(mockedGetPlayerDirectory).toHaveBeenCalledWith(
      expect.objectContaining({ q: 'Kohli' }),
    )
    expect(
      screen.getByRole('button', { name: /player:\s*V Kohli/i }),
    ).toBeInTheDocument()
  })

  it('shows a searching state while a query is in flight', async () => {
    let resolveSearch: (value: PlayerDirectoryResponse) => void
    mockedGetPlayerDirectory.mockReturnValue(
      new Promise((resolve) => {
        resolveSearch = resolve
      }),
    )
    renderPage()

    fireEvent.click(screen.getByRole('button', { name: /player:\s*select player/i }))
    await waitFor(
      () => expect(screen.getByText(/searching players/i)).toBeInTheDocument(),
      { timeout: 2000 },
    )
    resolveSearch!(directoryResponse)
    await waitFor(() =>
      expect(screen.getByRole('option', { name: /V Kohli/i })).toBeInTheDocument(),
    )
  })

  it('keeps submit disabled until a player is actually selected', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    renderPage()

    await openPlayerPicker()
    // Opening the picker alone must not enable submission.
    expect(screen.getByRole('button', { name: /generate prediction/i })).toBeDisabled()
    await selectPlayer('V Kohli')
    setDate('2026-12-15')
    expect(screen.getByRole('button', { name: /generate prediction/i })).not.toBeDisabled()
  })

  it('submits the exact backend request contract', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    await selectPlayer('V Kohli')
    selectFormat('odi')
    setDate('2026-12-15')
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
    await selectPlayer('V Kohli')
    selectFormat('test')
    setDate('2026-12-15')
    submit()

    await waitFor(() =>
      expect(mockedRequestPrediction).toHaveBeenCalledWith(
        expect.objectContaining({ format: 'test' }),
      ),
    )
  })

  it('requires a valid date before calling the API', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    renderPage()

    await loadDirectory()
    await selectPlayer('V Kohli')
    selectFormat('odi')
    submit()

    await waitFor(() =>
      expect(screen.getByText(/enter a valid match start date/i)).toBeInTheDocument(),
    )
    expect(mockedRequestPrediction).not.toHaveBeenCalled()
  })

  it('does not render the removed innings, opposition or venue inputs', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    renderPage()

    await loadDirectory()

    expect(screen.queryByLabelText(/innings number/i)).toBeNull()
    expect(screen.queryByLabelText(/opposition/i)).toBeNull()
    expect(screen.queryByLabelText(/venue/i)).toBeNull()
    expect(screen.queryByRole('button', { name: /clear venue/i })).toBeNull()
  })

  it('submits neutral defaults for the removed fields so the 7-field contract holds', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    await selectPlayer('V Kohli')
    selectFormat('odi')
    setDate('2026-12-15')
    submit()

    await waitFor(() =>
      expect(mockedRequestPrediction).toHaveBeenCalledWith(
        expect.objectContaining({
          innings_number: 1,
          opposition_team_id: null,
          venue_id: null,
          venue_name: null,
        }),
      ),
    )
  })

  it('renders a successful prediction response with actual fields', async () => {
    mockedGetPlayerDirectory.mockResolvedValue(directoryResponse)
    mockedRequestPrediction.mockResolvedValue(predictionResponse)
    renderPage()

    await loadDirectory()
    await selectPlayer('V Kohli')
    selectFormat('odi')
    setDate('2026-12-15')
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
    await selectPlayer('V Kohli')
    selectFormat('odi')
    setDate('2026-12-15')
    submit()

    await waitFor(() => expect(screen.getByText(/expected value/i)).toBeInTheDocument())
    expect(screen.getByText(/27\.10 runs/)).toBeInTheDocument()
    // The chart folds transformed SHAP columns back into human-readable raw predictors.
    expect(screen.getByText('Runs mean · last 5')).toBeInTheDocument()
    expect(screen.getByText('Career average')).toBeInTheDocument()
    expect(screen.getByText('+3.80')).toBeInTheDocument()
    expect(screen.getByText('−1.20')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /grouped shap feature impact chart/i })).toBeInTheDocument()
    expect(screen.getByText(/raises prediction/i)).toBeInTheDocument()
    expect(screen.getByText(/lowers prediction/i)).toBeInTheDocument()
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
    await selectPlayer('V Kohli')
    selectFormat('odi')
    setDate('2026-12-15')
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
    await selectPlayer('V Kohli')
    selectFormat('odi')
    setDate('2026-12-15')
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
    await selectPlayer('V Kohli')
    selectFormat('odi')
    setDate('2026-12-15')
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
    await selectPlayer('V Kohli')
    selectFormat('odi')
    setDate('2026-12-15')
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
    await selectPlayer('V Kohli')
    selectFormat('odi')
    setDate('2026-12-15')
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
    await selectPlayer('V Kohli')
    selectFormat('odi')
    setDate('2026-12-15')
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
    await selectPlayer('V Kohli')
    selectFormat('odi')
    setDate('2026-12-15')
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
