import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import DashboardLayout from '../../layouts/DashboardLayout'
import { AuthProvider } from '../../features/auth/AuthContext'
import { SIDEBAR_STORAGE_KEY } from './sidebarState'

function renderDashboard(initialPage?: string) {
  const entry = initialPage ? `/dashboard?page=${initialPage}` : '/dashboard'
  return render(
    <MemoryRouter initialEntries={[entry]}>
      <AuthProvider>
        <DashboardLayout>{(activePage) => <div data-testid="page">{activePage}</div>}</DashboardLayout>
      </AuthProvider>
    </MemoryRouter>,
  )
}

describe('Sidebar collapse/expand', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('collapses and expands via the toggle and exposes aria state', () => {
    renderDashboard()

    const desktopSidebar = document.getElementById('app-sidebar') as HTMLElement
    expect(desktopSidebar.className).toContain('w-60')

    const collapseButton = screen.getByRole('button', { name: /Collapse sidebar/i })
    expect(collapseButton).toHaveAttribute('aria-expanded', 'true')
    expect(collapseButton).toHaveAttribute('aria-controls', 'app-sidebar')

    fireEvent.click(collapseButton)

    expect(desktopSidebar.className).toContain('w-19')
    const expandButton = screen.getByRole('button', { name: /Expand sidebar/i })
    expect(expandButton).toHaveAttribute('aria-expanded', 'false')

    fireEvent.click(expandButton)
    expect(desktopSidebar.className).toContain('w-60')
    expect(screen.getByRole('button', { name: /Collapse sidebar/i })).toHaveAttribute(
      'aria-expanded',
      'true',
    )
  })

  it('resizes the main content through the shared grid shell when the sidebar collapses', () => {
    renderDashboard()
    const sidebar = document.getElementById('app-sidebar') as HTMLElement
    const content = screen.getByTestId('page').closest('div.flex.min-h-screen') as HTMLElement
    const shell = content.parentElement as HTMLElement

    // The sidebar and content live in one shared grid; the content column
    // reclaims whatever width the `auto` sidebar column leaves.
    expect(shell.className).toContain('md:grid')
    expect(shell.className).toContain('md:grid-cols-[auto_minmax(0,1fr)]')
    expect(shell.contains(sidebar)).toBe(true)
    expect(shell.contains(content)).toBe(true)
    // No fixed offset is reserved on the content wrapper.
    expect(content.className).not.toContain('ml-60')
    expect(content.className).not.toContain('ml-19')

    // The same collapsed state drives the sidebar width that sizes column 1.
    expect(sidebar.className).toContain('w-60')
    expect(sidebar.className).not.toContain('w-19')
    fireEvent.click(screen.getByRole('button', { name: /Collapse sidebar/i }))
    expect(sidebar.className).toContain('w-19')
    expect(sidebar.className).not.toContain('w-60')
    fireEvent.click(screen.getByRole('button', { name: /Expand sidebar/i }))
    expect(sidebar.className).toContain('w-60')
    expect(sidebar.className).not.toContain('w-19')
  })
  it('hides navigation labels and shows tooltips in the collapsed rail', () => {
    renderDashboard()

    const desktopNav = screen.getByRole('navigation', { name: 'Main navigation' })
    expect(within(desktopNav).getByText('Player Explorer')).toBeInTheDocument()
    expect(within(desktopNav).getByText('Player Explorer').closest('[role="tooltip"]')).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: /Collapse sidebar/i }))

    const collapsedLabel = within(desktopNav).getByText('Player Explorer')
    expect(collapsedLabel.closest('[role="tooltip"]')).not.toBeNull()
    // The label is only exposed as a tooltip, not as visible inline text.
    expect(within(desktopNav).queryByText('Player Explorer', { selector: 'span.truncate' })).toBeNull()
    const tooltips = within(desktopNav).getAllByRole('tooltip')
    expect(tooltips.map((tooltip) => tooltip.textContent)).toContain('Player Explorer')
    // Icons stay reachable via labels.
    expect(within(desktopNav).getByRole('button', { name: 'Overview' })).toBeInTheDocument()
  })

  it('keeps active route indicators visible in both states', () => {
    renderDashboard('explorer')

    const desktopNav = screen.getByRole('navigation', { name: 'Main navigation' })
    const activeItem = within(desktopNav).getByRole('button', { name: 'Player Explorer' })
    expect(activeItem).toHaveAttribute('aria-current', 'page')
    expect(activeItem.className).toContain('border-sage')

    fireEvent.click(screen.getByRole('button', { name: /Collapse sidebar/i }))
    const collapsedActive = within(desktopNav).getByRole('button', { name: 'Player Explorer' })
    expect(collapsedActive).toHaveAttribute('aria-current', 'page')
    expect(collapsedActive.className).toContain('border-sage')
  })

  it('persists the collapsed preference across remounts and restores it', () => {
    const { unmount } = renderDashboard()
    fireEvent.click(screen.getByRole('button', { name: /Collapse sidebar/i }))
    expect(window.localStorage.getItem(SIDEBAR_STORAGE_KEY)).toBe('true')
    unmount()

    renderDashboard()
    expect((document.getElementById('app-sidebar') as HTMLElement).className).toContain('w-19')
    expect(screen.getByRole('button', { name: /Expand sidebar/i })).toHaveAttribute(
      'aria-expanded',
      'false',
    )
  })

  it('falls back to expanded when localStorage is unavailable', () => {
    const originalGetItem = Storage.prototype.getItem
    const originalSetItem = Storage.prototype.setItem
    Storage.prototype.getItem = vi.fn(() => {
      throw new Error('storage disabled')
    })
    Storage.prototype.setItem = vi.fn(() => {
      throw new Error('storage disabled')
    })

    try {
      renderDashboard()
      expect((document.getElementById('app-sidebar') as HTMLElement).className).toContain('w-60')
      fireEvent.click(screen.getByRole('button', { name: /Collapse sidebar/i }))
      expect((document.getElementById('app-sidebar') as HTMLElement).className).toContain('w-19')
      expect(screen.getByRole('button', { name: /Expand sidebar/i })).toBeInTheDocument()
    } finally {
      Storage.prototype.getItem = originalGetItem
      Storage.prototype.setItem = originalSetItem
    }
  })

  it('navigates while collapsed and keeps the sidebar state', () => {
    renderDashboard()
    fireEvent.click(screen.getByRole('button', { name: /Collapse sidebar/i }))

    const desktopNav = screen.getByRole('navigation', { name: 'Main navigation' })
    fireEvent.click(within(desktopNav).getByRole('button', { name: 'Historical Analytics' }))

    expect(screen.getByTestId('page')).toHaveTextContent('Historical Analytics')
    expect((document.getElementById('app-sidebar') as HTMLElement).className).toContain('w-19')
  })
})

describe('Mobile navigation drawer', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('opens from the header control and closes after selecting a destination', () => {
    renderDashboard()

    const drawer = document.getElementById('app-sidebar-mobile') as HTMLElement
    expect(drawer.className).toContain('-translate-x-full')
    expect(drawer).toHaveAttribute('aria-hidden', 'true')

    const openButton = screen.getByRole('button', { name: /Open navigation/i })
    expect(openButton).toHaveAttribute('aria-expanded', 'false')

    fireEvent.click(openButton)
    expect(openButton).toHaveAttribute('aria-expanded', 'true')
    expect(drawer.className).toContain('translate-x-0')

    const mobileNav = within(drawer).getByRole('navigation', { name: 'Mobile navigation' })
    fireEvent.click(within(mobileNav).getByRole('button', { name: 'Player Comparison' }))

    expect(screen.getByTestId('page')).toHaveTextContent('Player Comparison')
    expect(drawer.className).toContain('-translate-x-full')
  })

  it('closes on Escape and via the close control', () => {
    renderDashboard()

    fireEvent.click(screen.getByRole('button', { name: /Open navigation/i }))
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(document.getElementById('app-sidebar-mobile')?.className).toContain('-translate-x-full')

    fireEvent.click(screen.getByRole('button', { name: /Open navigation/i }))
    fireEvent.click(screen.getByRole('button', { name: /Close navigation/i }))
    expect(document.getElementById('app-sidebar-mobile')?.className).toContain('-translate-x-full')
  })
})
