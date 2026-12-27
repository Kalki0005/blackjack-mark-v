import { useCallback, useEffect, useRef, useState } from 'react'

/** A short message that clears itself, plus copy-to-clipboard that reports through it. */
export function useToast() {
  const [toast, setToast] = useState('')
  const timer = useRef(null)
  useEffect(() => () => clearTimeout(timer.current), [])

  const showToast = useCallback((message) => {
    clearTimeout(timer.current)
    setToast(message)
    timer.current = setTimeout(() => setToast(''), 1600)
  }, [])

  const copyText = async (text, label = 'Copied') => {
    try { await navigator.clipboard.writeText(text); showToast(label) }
    catch { showToast('Copy failed') }
  }

  return { toast, showToast, copyText }
}
