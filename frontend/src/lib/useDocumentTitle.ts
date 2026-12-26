import { useEffect } from 'react'

/** Sets the browser tab / screen-reader page title: "<title> · TrialGraph". */
export function useDocumentTitle(title: string | null | undefined) {
  useEffect(() => {
    document.title = title ? `${title} · TrialGraph` : 'TrialGraph'
  }, [title])
}
