import { createContext, useContext } from 'react'

/**
 * Persisted sidebar preference.
 *
 * `expanded`   — full-width sidebar (240px) with labels.
 * `collapsed`  — compact icon-only rail (76px) with tooltips.
 *
 * The same key is read by the inline bootstrap script in `index.html` so the
 * first paint matches the stored preference and the layout does not flicker.
 */
export const SIDEBAR_STORAGE_KEY = 'beyond-xi:sidebar-collapsed'

export type SidebarMode = 'expanded' | 'collapsed'

export function readStoredSidebarMode(): SidebarMode {
  // Storage may be unavailable (SSR, privacy mode, disabled cookies, quota).
  try {
    if (typeof window === 'undefined') return 'expanded'
    return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === 'true' ? 'collapsed' : 'expanded'
  } catch {
    return 'expanded'
  }
}

export function writeStoredSidebarMode(mode: SidebarMode) {
  try {
    if (typeof window === 'undefined') return
    window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(mode === 'collapsed'))
  } catch {
    // Ignore: persistence is a progressive enhancement.
  }
}

export interface SidebarContextValue {
  /** Desktop sidebar state (expanded width vs compact rail). */
  collapsed: boolean
  toggleSidebar: () => void
  /** Mobile off-canvas drawer state. Independent from the desktop preference. */
  mobileOpen: boolean
  setMobileOpen: (open: boolean) => void
}

export const SidebarContext = createContext<SidebarContextValue>({
  collapsed: false,
  toggleSidebar: () => undefined,
  mobileOpen: false,
  setMobileOpen: () => undefined,
})

export function useSidebarContext() {
  return useContext(SidebarContext)
}
