import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import Header from './Header'

describe('Header', () => {
  it('removes Search Player and All Formats controls on the Overview page', () => {
    render(<Header pageTitle="Overview" format="All Formats" onFormatChange={vi.fn()} />)

    expect(screen.queryByPlaceholderText('Search players...')).not.toBeInTheDocument()
    expect(screen.queryByRole('group', { name: /Select cricket format/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^All Formats$/ })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Overview' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Analyst/i })).toBeInTheDocument()
  })

  it('preserves shared header functionality on other pages', () => {
    const onFormatChange = vi.fn()
    render(<Header pageTitle="Player Explorer" format="All Formats" onFormatChange={onFormatChange} />)

    expect(screen.getByText('API-backed dataset')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Player Explorer' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Analyst/i })).toBeInTheDocument()
  })

  it('keeps page-specific header banners and profile controls intact', () => {
    const { rerender } = render(
      <Header pageTitle="Performance Prediction" format="All Formats" onFormatChange={() => undefined} />,
    )

    expect(screen.queryByText(/Model training pending/i)).not.toBeInTheDocument()
    expect(screen.getByText('API-backed dataset')).toBeInTheDocument()

    rerender(<Header pageTitle="About the Project" format="All Formats" onFormatChange={() => undefined} />)
    expect(screen.getByText(/Methodology & Scope/i)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /Analyst/i }))
    expect(screen.getByRole('dialog', { name: /Analyst profile/i })).toBeInTheDocument()
  })
})
