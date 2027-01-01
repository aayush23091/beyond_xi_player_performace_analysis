import { render, screen } from '@testing-library/react'
import { BrowserRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { ForbiddenPage } from './ForbiddenPage'

describe('ForbiddenPage', () => {
  it('explains administrator access restriction and offers safe navigation', () => {
    render(
      <BrowserRouter>
        <ForbiddenPage reason="admin" />
      </BrowserRouter>,
    )

    expect(
      screen.getByRole('heading', { name: /Administrator access required/i }),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/Your account does not have administrator privileges/i),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /Return to public analytics/i }),
    ).toHaveAttribute('href', '/dashboard')
    expect(
      screen.getByRole('link', { name: /Back to home/i }),
    ).toBeInTheDocument()
  })

  it('uses a generic access restricted message for non-admin forbidden access', () => {
    render(
      <BrowserRouter>
        <ForbiddenPage />
      </BrowserRouter>,
    )

    expect(
      screen.getByRole('heading', { name: /Access restricted/i }),
    ).toBeInTheDocument()
    expect(screen.getByText(/does not have permission to view this page/)).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /Return to public analytics/i }),
    ).toHaveAttribute('href', '/dashboard')
  })
})
