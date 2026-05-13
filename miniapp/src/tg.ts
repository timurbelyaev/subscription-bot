interface TelegramWebApp {
  ready(): void
  expand(): void
  close(): void
  initData: string
  colorScheme: 'light' | 'dark'
  HapticFeedback: {
    impactOccurred(style: 'light' | 'medium' | 'heavy' | 'rigid' | 'soft'): void
    notificationOccurred(type: 'error' | 'success' | 'warning'): void
  }
  openLink(url: string): void
  BackButton: {
    show(): void
    hide(): void
    onClick(fn: () => void): void
    offClick(fn: () => void): void
  }
}

declare global {
  interface Window {
    Telegram?: { WebApp: TelegramWebApp }
  }
}

export const tg: TelegramWebApp | undefined = window.Telegram?.WebApp

export function haptic(type: 'impact' | 'success' | 'error' = 'impact'): void {
  if (!tg) return
  if (type === 'impact') tg.HapticFeedback.impactOccurred('medium')
  else tg.HapticFeedback.notificationOccurred(type)
}

export function openLink(url: string): void {
  if (tg) tg.openLink(url)
  else window.open(url, '_blank')
}
