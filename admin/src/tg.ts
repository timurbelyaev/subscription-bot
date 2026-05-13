declare global {
  interface Window {
    Telegram?: {
      WebApp: TelegramWebApp
    }
  }
}

interface TelegramWebApp {
  ready(): void
  expand(): void
  initData: string
  BackButton: {
    show(): void
    hide(): void
    onClick(fn: () => void): void
    offClick(fn: () => void): void
  }
  HapticFeedback: {
    impactOccurred(style: 'light' | 'medium' | 'heavy'): void
    notificationOccurred(type: 'success' | 'warning' | 'error'): void
  }
}

export const tg = window.Telegram?.WebApp ?? null

export function haptic(type?: 'success' | 'warning' | 'error'): void {
  if (!tg) return
  if (type) {
    tg.HapticFeedback.notificationOccurred(type)
  } else {
    tg.HapticFeedback.impactOccurred('light')
  }
}

export function getInitData(): string {
  return tg?.initData ?? ''
}
